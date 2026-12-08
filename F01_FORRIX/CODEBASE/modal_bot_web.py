#!/usr/bin/env python3
"""modal_bot_web.py — MURUS bot en mode WEBHOOK (pas de polling 24/7).

POURQUOI
    Le polling garde un conteneur Modal allume en continu (~5 $/mois meme
    inactif : c'est le "drip" de credit). Le webhook inverse le sens :
    Telegram APPELLE cet endpoint UNIQUEMENT quand il y a un message.
    Inactif = zero conteneur = zero cout. Et le 24/7 devient natif
    (plus besoin de watchdog Cloudflare).

ARCHITECTURE
    Telegram --POST /tg--> endpoint asgi (repond 200 tout de suite)
                         |
                         +-- spawn process_update(update)  (fonction Modal)
                                 - MURUS_SYNC=1 (jobs synchrones)
                                 - hydrate l'etat depuis Dict
                                 - handle_message(...)
                                 - flush l'etat vers Dict

SECRETS (secret nomme "murus-telegram")
    TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_USER_ID, GITHUB_TOKEN, GITHUB_REPO,
    TELEGRAM_WEBHOOK_SECRET (verifie via l'entete X-Telegram-Bot-Api-Secret-Token).

DEPLOIEMENT
    python -m modal deploy modal_bot_web.py
    puis deploy_all.py pose le webhook Telegram automatiquement.
"""
import os

import modal

APP_NAME = "murus-bot-web"
HERE = os.path.dirname(os.path.abspath(__file__))

app = modal.App(APP_NAME)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("modal", "fastapi[standard]", "pynacl")
    .add_local_file(os.path.join(HERE, "telegram_transcribe.py"), "/root/telegram_transcribe.py", copy=True)
    .add_local_file(os.path.join(HERE, "normalize_timestamped.py"), "/root/normalize_timestamped.py", copy=True)
    .add_local_file(os.path.join(HERE, "f02_bridge.py"), "/root/f02_bridge.py", copy=True)
    .add_local_file(os.path.join(HERE, "bot_state.py"), "/root/bot_state.py", copy=True)
    .add_local_file(os.path.join(HERE, "transcript_export.py"), "/root/transcript_export.py", copy=True)
    .add_local_file(
        os.path.join(HERE, "..", "..", "F02_KROEGER", "CODEBASE", "f02_core.py"),
        "/root/f02_core.py", copy=True)
    .add_local_file(
        os.path.join(HERE, "..", "..", "F02_KROEGER", "CODEBASE", "f02_github.py"),
        "/root/f02_github.py", copy=True)
)

_secret = modal.Secret.from_name("murus-telegram")


@app.function(image=image, secrets=[_secret], timeout=3600)
def process_update(update: dict) -> None:
    """Traite UN message Telegram (peut durer : jobs longs)."""
    os.environ["MURUS_SYNC"] = "1"   # jobs synchrones (pas de thread)
    import sys
    sys.path.insert(0, "/root")
    import telegram_transcribe as t
    import f02_bridge as b
    import bot_state

    msg = update.get("message") or {}
    if not msg:
        return
    print("[process_update] debut chat", (msg.get("chat") or {}).get("id"), "text=", (msg.get("text") or "")[:40], flush=True)
    bot_state.hydrate(t.state, "murus-botstate-f01", bot_state.F01_KEYS)
    bot_state.hydrate(b.state, "murus-botstate-f02", bot_state.F02_KEYS)
    try:
        t.handle_message(msg)
    except Exception as exc:
        print("[webhook] handle_message:", exc, flush=True)
        try:
            t.send("Erreur interne : " + str(exc)[:300])
        except Exception:
            pass
    finally:
        bot_state.flush(t.state, "murus-botstate-f01", bot_state.F01_KEYS)
        bot_state.flush(b.state, "murus-botstate-f02", bot_state.F02_KEYS)


@app.function(image=image, secrets=[_secret], timeout=120)
@modal.asgi_app()
def webhook():
    """Endpoint HTTP : recoit les updates Telegram, spawn, repond 200."""
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    web = FastAPI()

    @web.get("/")
    def root():
        return {"ok": True, "service": APP_NAME}

    @web.post("/tg")
    async def tg(request: Request):
        # secret partage via Dict (survit aux redeploiements, matche setWebhook)
        try:
            expected = await modal.Dict.from_name("murus-config", create_if_missing=True).get.aio("tg_webhook_secret") or ""
        except Exception:
            expected = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
        if expected:
            got = request.headers.get("x-telegram-bot-api-secret-token", "")
            if got != expected:
                return JSONResponse({"ok": False, "error": "bad secret"}, status_code=403)
        try:
            update = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "bad json"}, status_code=400)
        print("[webhook] recu update", update.get("update_id"), "spawn...", flush=True)
        await process_update.spawn.aio(update)
        print("[webhook] spawn OK", update.get("update_id"), flush=True)
        return {"ok": True}

    return web


@app.function(image=image, secrets=[_secret], timeout=120)
def register_webhook(web_url: str = "") -> dict:
    """Pose le webhook Telegram depuis Modal (le token y est deja, secret partage).

    Portable : deploy_all.py n'a pas besoin du token en local. Lit l'URL
    publique de l'endpoint, genere/reutilise le secret, appelle setWebhook.
    """
    import urllib.request
    import urllib.parse
    import json as _j
    import secrets as _secrets

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN absent du secret"}
    cfg = modal.Dict.from_name("murus-config", create_if_missing=True)
    wh_secret = cfg.get("tg_webhook_secret") or _secrets.token_urlsafe(24)
    cfg.put("tg_webhook_secret", wh_secret)
    if not web_url:
        web_url = webhook.get_web_url()
    hook = web_url.rstrip("/") + "/tg"
    q = urllib.parse.urlencode({"url": hook, "secret_token": wh_secret})
    try:
        with urllib.request.urlopen(
            f"https://api.telegram.org/bot{token}/setWebhook?{q}", timeout=30
        ) as r:
            data = _j.load(r)
        return {"ok": bool(data.get("ok")), "url": hook, "desc": data.get("description", "")}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


@app.function(image=image, secrets=[_secret], timeout=60)
def webhook_info() -> dict:
    """Renvoie l'etat du webhook Telegram (debug)."""
    import urllib.request
    import json as _j
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        return {"ok": False}
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getWebhookInfo", timeout=20) as r:
            return _j.load(r)
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}
