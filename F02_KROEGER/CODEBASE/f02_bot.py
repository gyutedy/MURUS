#!/usr/bin/env python3
"""f02_bot.py — F02 KROEGER : bot Telegram de decoupe de clips.

FLUX OPERATEUR
    1. /decoupe <github|modal> <vod_url>   -> memorise le moteur + le lien
    2. l'operateur envoie le JSON (fichier .json OU texte colle)
    3. le bot valide, lance la decoupe, renvoie chaque clip (fichier + lien)

CHOIX DU MOTEUR (obligatoire a chaque job, pas de defaut).
    - modal  : starmap, 1 conteneur/clip, budget + rotation (comme F01).
    - github : workflow matrix, gratuit, pas de rotation.
    - si github echoue -> le bot DEMANDE « passer sur Modal ? oui/non ».

COMMANDES
    /start, /aide          aide
    /decoupe <moteur> <url> prepare un job
    /annule                 annule le job en attente
    /statut                 etat
    /budget                 cout Modal consomme (partage avec F01)
"""
from __future__ import annotations

import json
import os
import threading

import modal  # disponible dans la sandbox Modal

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
ALLOWED = os.environ.get("TELEGRAM_ALLOWED_USER_ID", "").strip()
API = "https://api.telegram.org/bot" + TOKEN
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GITHUB_REPO = os.environ.get("GITHUB_REPO", "gyutedy/MURUS").strip()
GITHUB_REF = os.environ.get("GITHUB_REF", "main").strip()
MODAL_APP = "murus-clip"

state = {
    "busy": False,
    "last": "",
    "engine": None,      # moteur en attente pour le prochain JSON
    "vod_url": None,     # lien VOD en attente
    "pending": None,     # payload JSON en attente si github a echoue
}

import urllib.parse
import urllib.request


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
    payload = {"chat_id": ALLOWED, "text": str(text)[:3900], "disable_web_page_preview": True}
    if markup:
        payload["reply_markup"] = markup
    try:
        _telegram("sendMessage", payload=payload)
    except Exception as exc:
        print("[tg] send failed:", exc, flush=True)


def send_video(path, caption=""):
    boundary = "----f02bot7f3a"
    with open(path, "rb") as fh:
        blob = fh.read()
    parts = []

    def field(name, value):
        parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n").encode())

    field("chat_id", ALLOWED)
    if caption:
        field("caption", caption[:1000])
    field("supports_streaming", "true")
    parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"video\"; "
                  f"filename=\"{os.path.basename(path)}\"\r\nContent-Type: video/mp4\r\n\r\n").encode())
    body = b"".join(parts) + blob + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(API + "/sendVideo", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.load(resp)


def _download_file(file_id, dest):
    info = _telegram("getFile", params={"file_id": file_id})
    fpath = info["result"]["file_path"]
    url = f"https://api.telegram.org/file/bot{TOKEN}/{fpath}"
    with urllib.request.urlopen(url, timeout=120) as resp, open(dest, "wb") as fh:
        fh.write(resp.read())
    return dest


# --- execution ----------------------------------------------------------

def _run_modal(payload, vod_url):
    fn = modal.Function.from_name(MODAL_APP, "run_clips")
    return fn.remote(payload, vod_url)


def _run_github(payload, vod_url):
    import f02_github
    return f02_github.run(payload, vod_url, ALLOWED, token=GITHUB_TOKEN,
                          repo=GITHUB_REPO, ref=GITHUB_REF, wait_done=True)


def _handle_payload(text_json, engine, vod_url):
    """Valide le JSON, lance le moteur choisi, traite le resultat."""
    import f02_core
    try:
        tasks = f02_core.build_tasks(text_json, vod_url)  # validation
    except f02_core.ClipError as exc:
        send("❌ JSON refuse : " + str(exc)[:500])
        return
    payload = text_json if isinstance(text_json, dict) else json.loads(text_json)

    send(f"✂️ Découpe lancée sur *{engine}*\n{len(tasks)} clips · VOD : {vod_url}")
    try:
        if engine == "modal":
            res = _run_modal(payload, vod_url)
            clips = res.get("clips", [])
            m = res.get("metrics", {})
            send(f"✅ Modal terminé · {len(clips)} clips · cout ~{m.get('cost_estimate_usd', 0):.4f} $")
            for c in clips:
                send_text_clip(c)
        else:  # github
            res = _run_github(payload, vod_url)
            if res.get("conclusion") == "success" or res.get("jobs_failed", 0) == 0:
                send(f"✅ GitHub terminé · {res.get('jobs_ok', 0)} jobs OK\n{res.get('url', '')}")
            else:
                # echec -> demander permission de basculer sur Modal
                state["pending"] = {"payload": payload, "vod_url": vod_url}
                send(
                    f"⚠️ GitHub : {res.get('jobs_failed', 0)} job(s) en échec.\n"
                    f"{res.get('url', '')}\n\n"
                    "Passer sur Modal ?\nRéponds /oui ou /non.",
                )
    except Exception as exc:
        send("❌ Echec découpe : " + str(exc)[:800])
    finally:
        state["busy"] = False


def send_text_clip(c):
    caption = f"{c.get('clip_id')} · rank {c.get('rank')}\n{c.get('title_en','')}\n{c.get('title_fr','')}"
    # dans le cas modal, l'URL catbox est deja dans c["url"] ; le fichier n'est pas local
    send(f"{caption}\n🔗 {c.get('url','')}")


def _start_job(payload_json):
    engine = state.get("engine")
    vod = state.get("vod_url")
    if not engine or not vod:
        send("D'abord : /decoupe <github|modal> <vod_url>")
        return
    if state["busy"]:
        send("Une découpe est déjà en cours. /statut")
        return
    state["busy"] = True
    state["last"] = "en cours"
    threading.Thread(target=_handle_payload, args=(payload_json, engine, vod), daemon=True).start()


# --- message loop -------------------------------------------------------

def _extract_url(text):
    for tok in text.split():
        if tok.startswith("http://") or tok.startswith("https://"):
            return tok.strip()
    return None


def handle_message(msg):
    chat_id = str(msg.get("chat", {}).get("id", ""))
    text = (msg.get("text") or "").strip()
    if ALLOWED and chat_id != ALLOWED:
        return

    # fichier JSON recu
    doc = msg.get("document")
    if doc:
        fname = (doc.get("file_name") or "").lower()
        if fname.endswith(".json"):
            local = "/tmp/" + (doc.get("file_name") or "clip.json")
            try:
                _download_file(doc["file_id"], local)
                raw = open(local, encoding="utf-8", errors="replace").read()
            except Exception as exc:
                send("Téléchargement JSON échoué : " + str(exc)[:200])
                return
            _start_job(raw)
        else:
            send("Envoie un fichier .json (le JSON de découpe).")
        return

    lowered = text.lower()
    if text in ("/start", "/aide", "/help") or not text:
        send(
            "MURUS · F02 KROEGER (découpe de clips)\n\n"
            "1) /decoupe <github|modal> <vod_url>\n"
            "2) envoie le JSON de découpe (.json ou collé)\n\n"
            "/annule — annule le job en attente\n"
            "/statut — état\n"
            "/budget — coût Modal\n\n"
            "Le moteur se choisit à chaque job (github = gratuit, modal = payant/rapide)."
        )
        return

    if lowered.startswith("/decoupe"):
        parts = text.split()
        if len(parts) < 3:
            send("Usage : /decoupe <github|modal> <vod_url>")
            return
        engine = parts[1].lower()
        if engine not in ("github", "modal"):
            send("Moteur invalide : github ou modal.")
            return
        url = _extract_url(" ".join(parts[2:]))
        if not url:
            send("Lien VOD manquant.")
            return
        state["engine"] = engine
        state["vod_url"] = url
        send(f"Prêt · moteur={engine} · VOD={url}\nEnvoie maintenant le JSON de découpe.")
        return

    if lowered.startswith("/annule"):
        state["engine"] = state["vod_url"] = state["pending"] = None
        send("Job en attente annulé.")
        return

    if lowered.startswith("/statut"):
        send(f"Dernière tâche : {state['last'] or 'aucune'}\nEn cours : {'oui' if state['busy'] else 'non'}\n"
             f"Moteur prêt : {state.get('engine') or '-'}\nVOD prête : {state.get('vod_url') or '-'}")
        return

    if lowered.startswith("/budget"):
        try:
            sp = modal.Dict.from_name("murus-spend", create_if_missing=True)
            total = float(sp.get("total_usd", 0) or 0)
            send(f"💳 Cout Modal cumule : ~{total:.4f} $ (partage F01+F02)")
        except Exception as exc:
            send("Budget indisponible : " + str(exc)[:200])
        return

    # permission de basculer sur Modal apres echec GitHub
    if lowered in ("/oui", "oui", "/yes") and state.get("pending"):
        p = state["pending"]
        state["pending"] = None
        state["busy"] = True
        send("↪️ Bascule sur Modal…")
        threading.Thread(target=lambda: (_handle_payload(p["payload"], "modal", p["vod_url"])),
                         daemon=True).start()
        return
    if lowered in ("/non", "non", "/no"):
        state["pending"] = None
        send("D'accord, job laissé tel quel.")
        return

    # du texte qui ressemble a du JSON colle
    if text.lstrip().startswith("{") and '"clips"' in text:
        _start_job(text)
        return

    send("Commande inconnue. /aide")


def poll_loop():
    import time
    offset = 0
    send("F02 KROEGER prêt.")
    while True:
        try:
            resp = _telegram("getUpdates", params={"offset": offset, "timeout": 50})
            for upd in resp.get("result", []):
                offset = max(offset, upd.get("update_id", 0) + 1)
                m = upd.get("message") or {}
                if m:
                    handle_message(m)
        except Exception as exc:
            print("[poll]", exc, flush=True)
            time.sleep(5)


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN manquant")
    poll_loop()
