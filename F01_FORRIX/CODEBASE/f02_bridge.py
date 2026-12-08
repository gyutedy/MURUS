#!/usr/bin/env python3
"""f02_bridge.py — pont F02 KROEGER dans le bot MURUS (partage avec F01).

UN SEUL bot (@Kurogezadjz_bot) sert les deux fregates :
    F01 = /transcris /  (transcription)
    F02 = /decoupe    /  (decoupe de clips)

Ce module ne fait que le ROUTAGE F02. Il est appele par telegram_transcribe.py
avant le traitement generique des messages.

FLUX F02
    /decoupe <github|modal> <vod_url>   -> memorise moteur + lien
    l'operateur envoie le JSON (.json ou colle)
    -> decoupe, envoie chaque clip (fichier + lien) sur Telegram
    -> si GitHub echoue : demande « passer sur Modal ? /oui /non »

Etat : moteur + lien en attente + payload en attente (apres echec GitHub).
"""
from __future__ import annotations

import json
import threading

import modal

MODAL_APP = "murus-clip"
state = {
    "engine": None,
    "vod_url": None,
    "pending": None,
    "busy": False,
}



def _bg(target, args=()):
    """Background (polling) ou synchrone (webhook MURUS_SYNC=1)."""
    import os
    if os.environ.get("MURUS_SYNC") == "1":
        target(*args)
    else:
        threading.Thread(target=target, args=args, daemon=True).start()

def _persist_now():
    """Ecrit TOUT DE SUITE l'etat F02 dans le Dict (webhook)."""
    try:
        import modal as _m
        d = _m.Dict.from_name("murus-botstate-f02", create_if_missing=True)
        for k in ("engine", "vod_url", "pending", "busy"):
            d.put(k, state.get(k))
    except Exception:
        pass


def _looks_like_clip_pack(raw):
    """Vrai si `raw` est un pack de decoupe F02 (cle "clips"), pas un transcript."""
    try:
        obj = json.loads(raw)
    except Exception:
        return False
    if isinstance(obj, dict) and isinstance(obj.get("clips"), list):
        return True
    return False


def _gh_set_secret(name, value):
    """Pose/met a jour un secret GitHub (chiffre sealed-box libsodium).

    Necessaire pour changer le token Modal depuis Telegram : le bot met a jour
    MODAL_TOKEN_ID/SECRET dans les secrets du repo, puis /deploy reutilise ces
    secrets via GitHub Actions pour redeployer sur le nouveau compte.
    """
    import base64
    import json as _json
    import urllib.request
    from nacl import encoding, public

    env = _gh_env()
    token, repo = env["token"], env["repo"]
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/secrets/public-key", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        pk = _json.load(r)
    pub = public.PublicKey(pk["key"].encode(), encoding.Base64Encoder())
    sealed = public.SealedBox(pub).encrypt(value.encode())
    enc = base64.b64encode(sealed).decode()
    body = _json.dumps({"encrypted_value": enc, "key_id": pk["key_id"]}).encode()
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/secrets/{name}",
        data=body, method="PUT", headers={**headers, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status


def _gh_env():
    import os
    return {
        "token": os.environ.get("GITHUB_TOKEN", "").strip(),
        "repo": os.environ.get("GITHUB_REPO", "gyutedy/MURUS").strip(),
        "ref": os.environ.get("GITHUB_REF", "main").strip(),
    }


def _dispatch_deploy(send):
    """Declenche le workflow GitHub deploy.yml (redeploie toute la flotte sur Modal)."""
    import json as _json
    import urllib.request
    env = _gh_env()
    if not env["token"]:
        send("GITHUB_TOKEN absent : impossible de redeployer depuis Telegram.")
        return
    inputs = {"note": "via telegram"}
    # token Modal eventuellement memorise par /token -> passe en input (env au runtime)
    try:
        import modal as _m
        cfg = _m.Dict.from_name("murus-config", create_if_missing=True)
        tid = cfg.get("modal_token_id") or ""
        tsec = cfg.get("modal_token_secret") or ""
        if tid:
            inputs["modal_token_id"] = tid
        if tsec:
            inputs["modal_token_secret"] = tsec
    except Exception:
        pass
    # PAT GitHub durable du bot -> permet de recreer murus-telegram sur un compte neuf
    # (secrets.GITHUB_TOKEN dans Actions est ephemere ghs_, expire apres le run)
    gh_pat = env["token"]
    if gh_pat and not gh_pat.startswith("ghs_"):
        inputs["github_token"] = gh_pat
    url = f"https://api.github.com/repos/{env['repo']}/actions/workflows/deploy.yml/dispatches"
    body = _json.dumps({"ref": env["ref"], "inputs": inputs}).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": f"Bearer {env['token']}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            ok = resp.status in (201, 204)
    except Exception as exc:
        send(f"⚠️ Deploy GitHub échoué : {str(exc)[:300]}")
        return
    if ok:
        compte = f" (token Modal: {tid[:10]}…)" if inputs.get("modal_token_id") else " (secrets du repo)"
        send(
            "🚀 Redéploiement lancé sur GitHub Actions" + compte + ".\n"
            f"Suivi : https://github.com/{env['repo']}/actions/workflows/deploy.yml"
        )
    else:
        send("⚠️ GitHub a refusé la requête de deploy.")


def _run_modal(payload, vod_url):
    fn = modal.Function.from_name(MODAL_APP, "run_clips")
    return fn.remote(payload, vod_url)


def _run_github(payload, vod_url, chat_id):
    import f02_github
    env = _gh_env()
    return f02_github.run(payload, vod_url, chat_id, token=env["token"],
                          repo=env["repo"], ref=env["ref"], wait_done=True)


def _emit_clip(send, send_doc, c, local_path=None):
    """Envoie un clip : fichier si dispo localement, + lien direct."""
    caption = f"{c.get('clip_id')} · rank {c.get('rank')}\n{c.get('title_en','')}\n{c.get('title_fr','')}"
    sent_file = False
    if local_path:
        try:
            send_doc(local_path, caption)
            sent_file = True
        except Exception as exc:
            print("[f02] envoi fichier echoue:", exc, flush=True)
    if not sent_file:
        send(caption)
    if c.get("url"):
        send(f"🔗 {c.get('clip_id')} — lien direct:\n{c['url']}")


def _process(payload, engine, vod_url, chat_id, send, send_doc):
    """Valide, lance le moteur, traite le resultat. Tourne en thread."""
    import f02_core
    try:
        tasks = f02_core.build_tasks(payload, vod_url)
    except f02_core.ClipError as exc:
        send("❌ JSON refusé : " + str(exc)[:500])
        state["busy"] = False
        return
    payload = payload if isinstance(payload, dict) else json.loads(payload)

    send(f"✂️ Découpe lancée sur *{engine}*\n{len(tasks)} clips · VOD : {vod_url}")
    try:
        if engine == "modal":
            res = _run_modal(payload, vod_url)
            clips = res.get("clips", [])
            m = res.get("metrics", {})
            send(f"✅ Modal terminé · {len(clips)} clips · coût ~{m.get('cost_estimate_usd', 0):.4f} $")
            for c in clips:
                _emit_clip(send, send_doc, c)
        else:  # github
            res = _run_github(payload, vod_url, chat_id)
            if res.get("conclusion") == "success" or res.get("jobs_failed", 0) == 0:
                send(f"✅ GitHub terminé · {res.get('jobs_ok', 0)} jobs OK\n{res.get('url','')}")
            else:
                state["pending"] = {"payload": payload, "vod_url": vod_url, "chat_id": chat_id}
                send(
                    f"⚠️ GitHub : {res.get('jobs_failed', 0)} job(s) en échec.\n"
                    f"{res.get('url','')}\n\nPasser sur Modal ? Réponds /oui ou /non.",
                )
    except Exception as exc:
        send("❌ Échec découpe : " + str(exc)[:800])
    finally:
        state["busy"] = False
        _persist_now()


def _start(payload_json, chat_id, send, send_doc):
    if not state.get("engine") or not state.get("vod_url"):
        send("D'abord : /decoupe <github|modal> <vod_url>")
        return
    if state["busy"]:
        send("Une découpe est déjà en cours. /statut")
        return
    state["busy"] = True
    _persist_now()
    _bg(_process, (payload_json, state["engine"], state["vod_url"], chat_id, send, send_doc))


def maybe_handle(message, text, lowered, send, send_doc, download_file):
    """Retourne True si le message a ete traite par F02, False sinon.

    send(text)            : envoie un texte
    send_doc(path, cap)   : envoie un fichier
    download_file(fid, d) : telecharge un fichier Telegram vers d
    """
    chat_id = str(message.get("chat", {}).get("id", ""))

    # 0. commande /deploy -> redeploie toute la flotte via GitHub Actions
    if lowered.startswith("/deploy"):
        send("⏳ Demande de redeploiement complet…")
        _bg(_dispatch_deploy, (send,))
        return True

    # 0bis. /token <ak-...> <as-...> -> change le compte Modal (au prochain /deploy)
    if lowered.startswith("/token") or lowered.startswith("/modal-token"):
        parts = text.split()
        ids = [p for p in parts[1:] if p.startswith("ak-")]
        secs = [p for p in parts[1:] if p.startswith("as-")]
        if not ids or not secs:
            send("Usage : /token ak-XXXX as-YYYY\n\n"
                 "Colle l'ID et le SECRET du nouveau compte Modal.\n"
                 "(modal.com → Settings → API Tokens → Create token)\n"
                 "Ensuite : /deploy pour redéployer la flotte sur ce compte.")
            return True
        try:
            import modal as _m
            cfg = _m.Dict.from_name("murus-config", create_if_missing=True)
            cfg.put("modal_token_id", ids[0])
            cfg.put("modal_token_secret", secs[0])
            send("✅ Token Modal enregistré.\n"
                 f"ID : {ids[0][:10]}…\n\n"
                 "Envoie /deploy pour redéployer toute la flotte sur ce compte.")
        except Exception as exc:
            send("❌ Échec enregistrement token : " + str(exc)[:400])
        return True
    if lowered.startswith("/decoupe"):
        parts = text.split()
        if len(parts) < 3:
            send("Usage : /decoupe <github|modal> <vod_url>")
            return True
        engine = parts[1].lower()
        if engine not in ("github", "modal"):
            send("Moteur invalide : github ou modal.")
            return True
        url = None
        for tok in " ".join(parts[2:]).split():
            if tok.startswith("http://") or tok.startswith("https://"):
                url = tok.strip()
                break
        if not url:
            send("Lien VOD manquant.")
            return True
        state["engine"] = engine
        state["vod_url"] = url
        send(f"Prêt · moteur={engine} · VOD={url}\nEnvoie maintenant le JSON de découpe (.json ou collé).")
        return True

    # 2. fichier JSON — SEULEMENT si c'est un pack de decoupe (cle "clips").
    #    Un transcript JSON {segments|words} doit passer a F01 (normalisation).
    doc = message.get("document")
    if doc and (doc.get("file_name") or "").lower().endswith(".json"):
        local = "/tmp/" + (doc.get("file_name") or "clip.json")
        try:
            download_file(doc["file_id"], local)
            raw = open(local, encoding="utf-8", errors="replace").read()
        except Exception as exc:
            send("Téléchargement JSON échoué : " + str(exc)[:200])
            return True
        if not _looks_like_clip_pack(raw):
            return False  # ce n'est pas un pack F02 : laisse F01 normaliser
        _start(raw, chat_id, send, send_doc)
        return True

    # 3. texte ressemblant a un JSON de decoupe
    if text.lstrip().startswith("{") and '"clips"' in text:
        _start(text, chat_id, send, send_doc)
        return True

    # 4. permission de basculer sur Modal apres echec GitHub
    if lowered in ("/oui", "oui", "/yes") and state.get("pending"):
        p = state["pending"]
        state["pending"] = None
        state["busy"] = True
        send("↪️ Bascule sur Modal…")
        _bg(_process, (p["payload"], "modal", p["vod_url"], p["chat_id"], send, send_doc))
        return True
    if lowered in ("/non", "non", "/no") and state.get("pending"):
        state["pending"] = None
        send("D'accord, job laissé tel quel.")
        return True

    return False
