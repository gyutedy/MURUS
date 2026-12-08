#!/usr/bin/env python3
"""telegram_transcribe.py — pont Telegram <-> Modal pour la transcription.

POURQUOI CE FICHIER
    L'operateur ne travaille plus depuis son PC. Il envoie une URL de VOD dans
    Telegram ; le travail tourne sur Modal ; le transcript revient. Si le PC
    s'eteint, rien ne s'arrete : le bot tourne lui-meme dans une sandbox Modal.

ARCHITECTURE (pas de session a maintenir)
    Telegram  --polling-->  ce bot (sandbox Modal)  -->  transcribe_url (GPU)
                                   |
                                   +--> repond dans Telegram (resume + fichier)

    Pas de webhook public a configurer, pas de watchdog, pas de cron : le bot
    fait du long-polling Telegram depuis la sandbox. Rien a surveiller.

COMMANDES
    /start          aide
    /transcris URL  lance la transcription (fr/en auto selon /langue)
    /langue en|fr   choisit la langue du transcript (defaut en)
    /statut         etat de la derniere tache
    /aide

SECRETS (env, jamais dans le code)
    TELEGRAM_BOT_TOKEN          token du bot
    TELEGRAM_ALLOWED_USER_ID    seul utilisateur autorise
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid

# une ligne de transcript [HH:MM:SS] texte
import re as _re
_TS_LINE = _re.compile(r"^\s*\[\d{1,2}:\d{2}:\d{2}\]\s*\S")

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
ALLOWED = os.environ.get("TELEGRAM_ALLOWED_USER_ID", "").strip()
API = "https://api.telegram.org/bot" + TOKEN

state = {
    "language": "en",
    "chunks": 0,
    "busy": False,
    "last": "",
}



def _bg(target, args=()):
    """Lance en arriere-plan (polling) OU en synchrone (webhook).

    En mode webhook (MURUS_SYNC=1), un worker Modal rend la main apres la
    requete : les threads seraient tues. On execute donc le job en direct
    (la reponse HTTP a deja ete renvoyee par l'endpoint avant).
    """
    if os.environ.get("MURUS_SYNC") == "1":
        target(*args)
    else:
        threading.Thread(target=target, args=args, daemon=True).start()


def _persist_now():
    """Ecrit TOUT DE SUITE busy/last dans le Dict (webhook).

    Sinon /statut, qui tourne dans un AUTRE conteneur, ne verrait rien avant
    la fin du job. Rend l'etat visible pendant qu'un job tourne.
    """
    try:
        import modal as _m
        d = _m.Dict.from_name("murus-botstate-f01", create_if_missing=True)
        for k in ("language", "chunks", "last", "busy"):
            d.put(k, state.get(k))
    except Exception:
        pass

def _telegram(method, params=None, payload=None, timeout=60):
    url = API + "/" + method
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def send(text, markup=None):
    payload = {"chat_id": ALLOWED, "text": text[:3900], "disable_web_page_preview": True}
    if markup:
        payload["reply_markup"] = markup
    try:
        _telegram("sendMessage", payload=payload)
    except Exception as exc:
        print("[tg] send failed:", exc, flush=True)


def send_document(path, caption=""):
    """Envoie le transcript JSON comme fichier Telegram (multipart maison)."""
    import mimetypes
    boundary = "----murus" + str(int(time.time() * 1000))
    parts = []

    def field(name, value):
        parts.append(
            (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n").encode()
        )

    field("chat_id", ALLOWED)
    if caption:
        field("caption", caption[:1000])
    with open(path, "rb") as fh:
        blob = fh.read()
    fname = os.path.basename(path)
    ctype = mimetypes.guess_type(fname)[0] or "application/json"
    parts.append(
        (f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{fname}\"\r\n"
         f"Content-Type: {ctype}\r\n\r\n").encode() + blob + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)
    req = urllib.request.Request(
        API + "/sendDocument", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)


def _extract_url(text: str) -> str:
    for token in text.split():
        if token.startswith("http://") or token.startswith("https://"):
            return token.strip()
    return ""


def _billing():
    """Lit le cout Modal via le CLI. Rend un dict ou None si indisponible.

    On lit metered_cost (ce qui a ete consomme au total) et credits (ce qui a
    ete applique). Le delta entre avant et apres une tache = son cout reel.
    """
    import subprocess
    try:
        out = subprocess.run(
            [sys.executable, "-m", "modal", "billing", "summary", "--json"],
            capture_output=True, text=True, timeout=60,
        )
        if out.returncode != 0:
            return None
        d = json.loads(out.stdout)
        return {
            "metered": float(d.get("metered_cost") or 0),
            "billed": float(d.get("billed_cost") or 0),
            "credits": float((d.get("adjustments") or {}).get("credits") or 0),
        }
    except Exception as exc:
        print("[billing] indisponible:", exc, flush=True)
        return None


def _cost_line(result):
    """Cout estime depuis les metriques renvoyees par le service Modal."""
    m = (result or {}).get("metrics") or {}
    cost = m.get("cost_estimate_usd")
    if cost is None:
        return ""
    secs = m.get("compute_s") or 0
    return f"cout : ~{cost:.4f} $ ({secs:.0f}s calcul)\n"


# --- alertes budget -----------------------------------------------------
# Fractions du seuil ou l'on previent AVANT de le depasser ("bientot fini").
WARN_RATIOS = (0.8, 0.95)


# Seuil d'alerte par defaut : 1 $ (prevention a 80% = 0.80, 95% = 0.95, alerte a 1.00)
DEFAULT_THRESHOLD_USD = 1.0


def _budget_threshold(sp):
    """Seuil d'alerte en $.

    - non defini        -> DEFAULT_THRESHOLD_USD (1 $)
    - defini a 0        -> None  (alertes desactivees)
    - defini a N > 0    -> N
    """
    try:
        v = sp.get("alert_threshold_usd")
    except Exception:
        return DEFAULT_THRESHOLD_USD
    if v is None or v == "":
        return DEFAULT_THRESHOLD_USD
    try:
        fv = float(v)
    except Exception:
        return DEFAULT_THRESHOLD_USD
    return None if fv <= 0 else fv


def _check_budget_alert(sp, total_usd):
    """Alerte Telegram quand le cout approche ou depasse le seuil.

    Seuil par defaut 1 $ (voir _budget_threshold). Prevention a 80% et 95%,
    puis alerte au depassement. Chaque palier une seule fois.
    Si le seuil vaut 0 (desactive), aucune alerte.
    """
    try:
        seuil = _budget_threshold(sp)
        if seuil is None:
            return
        # 1) avertissements AVANT le seuil (budget "presque fini")
        for ratio in WARN_RATIOS:
            cap = seuil * ratio
            flag = f"warned_{int(ratio * 100)}"
            if total_usd >= cap and total_usd < seuil and not sp.get(flag):
                sp.put(flag, True)
                reste = seuil - total_usd
                send(
                    f"⏳ Budget bientot epuise ({int(ratio * 100)}%)\n"
                    f"cout cumule : ~{total_usd:.4f} $\n"
                    f"seuil fixe : {seuil:.2f} $ — reste {reste:.4f} $\n\n"
                    "/budget pour le detail, /seuil N pour augmenter."
                )
        # 2) seuil atteint/depasse (une seule fois)
        if total_usd >= seuil and not sp.get("alerted"):
            sp.put("alerted", True)
            send(
                "\u26a0\ufe0f Budget atteint\n"
                f"cout cumule : ~{total_usd:.4f} $\n"
                f"seuil fixe : {seuil:.2f} $\n\n"
                "/seuil 0 pour couper les alertes, ou /seuil N pour changer."
            )
    except Exception as exc:
        print("[budget-alert]", exc, flush=True)


def _do_transcription(source, kind="url"):
    """Tache de fond. kind='url' (YouTube/Twitch/Kick) ou 'file' (fichier local)."""
    state["busy"] = True
    state["last"] = "en cours"
    _persist_now()
    label = source if kind == "url" else "fichier : " + str(source)
    send(f"🧠 Transcription lancee sur Modal…\n{label}\n\nTu peux fermer, ca tourne dans le cloud.")
    try:
        import modal
        if kind == "url":
            fn = modal.Function.from_name("murus-transcribe", "transcribe_url")
            result = fn.remote(source, language=state["language"], chunks=state.get("chunks", 0))
        else:
            import base64, os
            with open(source, "rb") as fh:
                data_b64 = base64.b64encode(fh.read()).decode("ascii")
            fn = modal.Function.from_name("murus-transcribe", "transcribe_upload")
            result = fn.remote(data_b64, filename=os.path.basename(source),
                                language=state["language"], chunks=state.get("chunks", 0))
        words = result.get("total_words", 0)
        lang = result.get("language", "?")
        dur = result.get("duration_s")
        cost = _cost_line(result)
        head = "✅ Transcript pret\n"
        mid = f"langue : {lang}\nmots : {words}\n"
        tail = f"duree : {dur:.0f}s\n" if isinstance(dur, (int, float)) else ""
        summary = head + cost + mid + tail
        # ecrit un fichier temporaire et l'envoie
        vid = result.get("vod_id", "vod")
        path = f"/tmp/{vid}_transcript.json"
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        send_document(path, caption=summary)
        # variante ULTRA-compacte + tranches collables pour le cerveau (Gemini).
        # Le cerveau ne peut PAS lire un .json attache : il faut coller le texte.
        try:
            import transcript_export as tx
            upath = f"/tmp/{vid}_transcript_ultra.json"
            with open(upath, "w", encoding="utf-8") as fh:
                fh.write(tx.ultra_json(result))
            send_document(upath, caption="📦 ULTRA (~4x plus petit) — a attacher au cerveau")
            sl = tx.slices(result, window_s=900)
            if sl:
                send(f"✂️ {len(sl)} tranches de 15 min pretes (a coller au cerveau, une par une).")
                for s in sl:
                    spath = f"/tmp/{vid}_slice_{s['index']:02d}.txt"
                    with open(spath, "w", encoding="utf-8") as fh:
                        fh.write(s["text"])
                    send_document(spath, caption=f"tranche {s['index']}/{len(sl)} · {s['start']:.0f}-{s['end']:.0f}s · {s['n_words']} mots")
        except Exception as _e:
            print("[ultra] ", _e, flush=True)
        # extrait lisible : premieres phrases reconstituees
        segs = result.get("segments") or []
        preview = " ".join(s.get("text", "") for s in segs[:5]).strip()
        if preview:
            send("Apercu :\n" + preview[:1500])
        # compteur persistant (budget estime)
        try:
            import modal as _m
            _sp = _m.Dict.from_name("murus-spend", create_if_missing=True)
            _c = (result.get("metrics") or {}).get("cost_estimate_usd") or 0
            _total = float(_sp.get("total_usd", 0) or 0) + float(_c)
            _sp.put("total_usd", _total)
            _sp.put("runs", int(_sp.get("runs", 0) or 0) + 1)
            _sp.put("words", int(_sp.get("words", 0) or 0) + int(words or 0))
            _check_budget_alert(_sp, _total)
        except Exception as _e:
            print("[spend] compteur:", _e, flush=True)
        state["last"] = "termine"
        _persist_now()
    except Exception as exc:
        send("❌ Echec transcription : " + str(exc)[:1500])
        state["last"] = "echec"
        _persist_now()
    finally:
        state["busy"] = False
        _persist_now()


def _looks_like_transcript(text):
    """Vrai si le texte est un transcript exploitable, tous formats confondus.

    - lignes `[HH:MM:SS] ...` (>=3)
    - SRT/VTT : presence de `-->` avec des timestamps
    - JSON `{segments|words|utterances|chunks:[...]}` (transcript, pas pack clips)
    """
    if not text:
        return False
    s = text.strip()
    n = sum(1 for ln in text.splitlines() if _TS_LINE.match(ln.strip()))
    if n >= 3:
        return True
    if "-->" in s and any(c.isdigit() for c in s):
        return True
    if s.startswith("{") or s.startswith("["):
        try:
            import json as _json
            obj = _json.loads(s)
            if isinstance(obj, list):
                return True
            if isinstance(obj, dict):
                if isinstance(obj.get("clips"), list):
                    return False  # pack de decoupe F02, pas un transcript
                for k in ("words", "segments", "utterances", "chunks"):
                    if isinstance(obj.get(k), list) and obj.get(k):
                        return True
        except Exception:
            return False
    return False


def _handle_transcript(text, label="texte colle"):
    """Normalise un transcript [HH:MM:SS] deja fourni (pas de whisper)."""
    try:
        import json as _json
        import normalize_timestamped as nz
        data = nz.normalize(text, language=state["language"])
        out = "/tmp/transcript.json"
        with open(out, "w", encoding="utf-8") as fh:
            _json.dump(data, fh, ensure_ascii=False)
        send(f"✅ Transcript normalise ({label})\n{data['total_words']} mots · {len(data['cues'])} cues · {data['duration_s']}s")
        send_document(out, f"transcript_{data['total_words']}mots.json")
        state["last"] = f"ok transcript ({data['total_words']} mots)"
    except Exception as exc:
        send("Transcript illisible : " + str(exc)[:300])
        state["last"] = "erreur transcript"


def _download_tg_file(file_id, dest):
    info = _telegram("getFile", params={"file_id": file_id})
    fpath = info["result"]["file_path"]
    url = f"https://api.telegram.org/file/bot{TOKEN}/{fpath}"
    with urllib.request.urlopen(url, timeout=120) as resp, open(dest, "wb") as out:
        out.write(resp.read())
    return dest


def _handle_upload(file_obj):
    """Telecharge un fichier Telegram puis lance la transcription (entree 4)."""
    if state["busy"]:
        send("Une transcription est deja en cours. /statut")
        return
    file_id = file_obj.get("file_id")
    fname = file_obj.get("file_name") or ("voice.ogg" if file_obj.get("voice") or file_obj.get("duration") and "voice" in file_obj else "upload.m4a")
    size = file_obj.get("file_size") or 0
    # limite Telegram Bot API : 20 Mo en telechargement
    if size > 20 * 1024 * 1024:
        send("Fichier > 20 Mo : Telegram limite les bots a 20 Mo. Decoupe-le ou partage un lien.")
        return
    try:
        info = _telegram("getFile", params={"file_id": file_id})
        fpath = info["result"]["file_path"]
        url = f"https://api.telegram.org/file/bot{TOKEN}/{fpath}"
        local = "/tmp/" + (fname or "upload.m4a")
        with urllib.request.urlopen(url, timeout=120) as resp, open(local, "wb") as out:
            out.write(resp.read())
    except Exception as exc:
        send("Telechargement du fichier echoue : " + str(exc)[:200])
        return
    # un fichier texte de transcript -> normalisation directe, pas de whisper
    if fname.lower().endswith((".txt", ".srt", ".vtt", ".json")):
        try:
            text = open(local, encoding="utf-8", errors="replace").read()
        except Exception as exc:
            send("Lecture du fichier echouee : " + str(exc)[:200])
            return
        _handle_transcript(text, fname)
        return
    _bg(_do_transcription, (local, "file"))


def handle_message(message):
    global state
    chat_id = str(message.get("chat", {}).get("id", ""))
    text = (message.get("text") or "").strip()

    # whitelist stricte : un seul utilisateur
    if ALLOWED and chat_id != ALLOWED:
        print("[tg] message refuse (user non autorise):", chat_id, flush=True)
        return

    # F02 KROEGER (decoupe de clips) : route /decoupe, .json, JSON colle, /oui /non
    try:
        import f02_bridge
        if f02_bridge.maybe_handle(message, text, text.lower(), send, send_document, _download_tg_file):
            return
    except Exception as exc:
        print("[f02] route error:", exc, flush=True)

    # ENTRÉE 5 : transcript deja pret, colle dans le chat (format [HH:MM:SS])
    if _looks_like_transcript(text):
        _handle_transcript(text, "texte colle")
        return

    # ENTRÉE 4 : fichier audio/video attaché (document, audio, video, voice)
    file_obj = message.get("document") or message.get("audio") or message.get("video") or message.get("voice")
    if file_obj:
        _handle_upload(file_obj)
        return

    lowered = text.lower()

    if text in ("/start", "/aide", "/help") or not text:
        send(
            "MURUS · transcription (F01) + découpe (F02)\n\n"
            "F01: /transcris <url de VOD> → transcription word-level.\n"
            "F02: /decoupe <github|modal> <vod_url> puis envoie le JSON → clips.\n"
            "     /deploy → redéploie toute la flotte (via GitHub Actions).\n\n"
            "⚙️ Compte Modal : /token ak-XXXX as-YYYY (change de compte, puis /deploy)\n\n"
            "Envoie /transcris <url de VOD> pour lancer une transcription sur Modal.\n"
            "/langue en|fr — langue du transcript (defaut en)\n"
            "/chunks N — decoupe en N morceaux paralleles (2-16)\n"
            "/statut — etat de la derniere tache\n"
            "/budget — cout Modal consomme et credits\n"
            "/seuil N — alerte quand le cout cumule depasse N $ (/seuil 0 = off)\n\n"
            "Entrées acceptées :\n"
            "  • lien YouTube / Twitch / Kick (colle-le)\n"
            "  • fichier audio ou vidéo (envoie-le en pièce jointe)\n\n"
            "Rien ne tourne sur ton PC : tout se fait dans le cloud."
        )
        return

    if lowered.startswith("/langue") or lowered.startswith("/language"):
        parts = text.split()
        if len(parts) >= 2 and parts[1][:2].lower() in ("en", "fr"):
            state["language"] = parts[1][:2].lower()
            send(f"Langue : {state['language']}")
        else:
            send("Usage : /langue en  |  /langue fr")
        return

    if lowered.startswith("/statut") or lowered.startswith("/status"):
        last = state['last'] or 'aucune'
        en_cours = 'oui' if state['busy'] else 'non'
        chunks = state.get('chunks', 0) or 'auto'
        if not state['last']:
            send("📊 Statut MURUS\n\n"
                 "Aucune tache depuis le demarrage.\n"
                 "En cours : non\n"
                 f"Chunks : {chunks}\n\n"
                 "Le bot est vivant et t'ecoute.\n"
                 "Envoie /aide pour les commandes, ou /transcris <url> pour lancer.")
        else:
            send(f"📊 Statut MURUS\n\n"
                 f"Derniere tache : {last}\n"
                 f"En cours : {en_cours}\n"
                 f"Chunks : {chunks}")
        return

    if lowered.startswith("/budget") or lowered.startswith("/cout"):
        try:
            import modal
            spend = modal.Dict.from_name("murus-spend", create_if_missing=True)
            total = float(spend.get("total_usd", 0) or 0)
            runs = int(spend.get("runs", 0) or 0)
            words = int(spend.get("words", 0) or 0)
            seuil = _budget_threshold(spend)
        except Exception as exc:
            send("Budget indisponible : " + str(exc)[:200])
            return
        if seuil is not None:
            reste = seuil - total
            ligne = (f"seuil fixe : {seuil:.2f} $ (reste {reste:.4f} $)\n"
                     if reste >= 0 else
                     f"seuil fixe : {seuil:.2f} $ (DEPASSE de {-reste:.4f} $)\n")
        else:
            ligne = "alertes   : desactivees (/seuil N pour reactiver)\n"
        send(
            "💳 Budget MURUS (estime)\n"
            f"taches    : {runs}\n"
            f"mots      : {words}\n"
            f"cout total: ~{total:.4f} $\n"
            f"{ligne}\n"
            "Estimation CPU (0.0473 $/h x 2 cores).\n"
            "Solde reel : modal.com -> Usage & Billing.\n"
            f"Seuil par defaut : {DEFAULT_THRESHOLD_USD:.0f} $. /seuil N pour changer, /seuil 0 pour couper."
        )
        return

    if lowered.startswith("/seuil") or lowered.startswith("/limite"):
        parts = text.split()
        try:
            import modal
            spend = modal.Dict.from_name("murus-spend", create_if_missing=True)
        except Exception as exc:
            send("Impossible de lire le budget : " + str(exc)[:200])
            return
        if len(parts) < 2:
            seuil = _budget_threshold(spend)
            send(f"Seuil actuel : {seuil:.2f} $" if seuil else "Alertes budget desactivees (/seuil N pour reactiver).")
            return
        try:
            n = float(parts[1].replace(",", "."))
        except ValueError:
            send("Usage : /seuil 1   (en dollars)  |  /seuil 0 pour desactiver")
            return
        for f in ("alerted", "warned_80", "warned_95"):
            spend.put(f, False)
        if n <= 0:
            spend.put("alert_threshold_usd", 0)
            send("Alertes budget desactivees. /seuil N pour les reactiver.")
        else:
            spend.put("alert_threshold_usd", n)
            send(f"Seuil fixe : {n:.2f} $. Prevention a 80% et 95%, alerte au depassement.")
        return

    if lowered.startswith("/chunks"):
        parts = text.split()
        try:
            n = int(parts[1]) if len(parts) >= 2 else 0
        except ValueError:
            n = 0
        state["chunks"] = max(0, min(n, 16))
        send(f"Chunks : {state['chunks'] or 'auto'}")
        return

    if lowered.startswith("/transcris") or lowered.startswith("/transcribe"):
        url = _extract_url(text) or _extract_url("/".join(text.split()[1:]))
        if not url:
            send("Donne une URL : /transcris https://twitch.tv/videos/123")
            return
        if state["busy"]:
            send("Une transcription est deja en cours. Attends /statut.")
            return
        _bg(_do_transcription, (url,))
        return

    # message libre contenant une URL -> on lance direct
    url = _extract_url(text)
    if url:
        if state["busy"]:
            send("Une transcription est deja en cours.")
            return
        _bg(_do_transcription, (url,))
        return

    send("Commande inconnue. /aide pour la liste.")


def poll_loop():
    # VERROU DISTRIBUE : une seule instance poll Telegram a la fois.
    # Sans ca, deux sandbox font getUpdates en parallele -> HTTP 409 Conflict.
    import modal
    instance_id = uuid.uuid4().hex[:8]
    lock = modal.Dict.from_name("murus-bot-lock", create_if_missing=True)
    lock_stale = 120  # secondes sans battement = instance morte

    def try_own():
        now = time.time()
        try:
            owner = lock.get("owner", "")
            beat = float(lock.get("beat", 0) or 0)
        except Exception:
            owner, beat = "", 0.0
        if owner and owner != instance_id and (now - beat) < lock_stale:
            return False
        lock.put("owner", instance_id)
        lock.put("beat", now)
        return True

    def beat():
        try:
            lock.put("owner", instance_id)
            lock.put("beat", time.time())
        except Exception:
            pass

    def still_owner():
        try:
            return lock.get("owner", "") == instance_id
        except Exception:
            return True

    if not try_own():
        print(f"[tg] instance {instance_id} : verrou detenu ailleurs, arret.", flush=True)
        return
    print(f"[tg] bot demarre (instance {instance_id})", flush=True)
    offset = 0
    while True:
        if not still_owner():
            print(f"[tg] instance {instance_id} : verrou perdu, arret.", flush=True)
            return
        beat()
        try:
            resp = _telegram("getUpdates", params={"offset": offset, "timeout": 50})
            for upd in resp.get("result", []):
                offset = max(offset, upd.get("update_id", 0) + 1)
                msg = upd.get("message") or {}
                if msg:
                    handle_message(msg)
        except Exception as exc:
            print("[tg] poll error:", exc, flush=True)
            time.sleep(5)


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN manquant")
    poll_loop()
