#!/usr/bin/env python3
"""modal_watchdog.py — relance le bot Telegram s'il est tombe.

MECANISME (repris de TECHPRIEST)
    Un cron Cloudflare (toutes les 5 min) appelle cet endpoint.
    L'endpoint verifie si l'app `murus-bot` a un conteneur actif.
    Sinon, il relance run_bot en detache.

    Pourquoi ca vit : une sandbox Modal a un timeout (24h ici). Quand elle
    meurt, le watchdog la relance en < 5 min. Aucun PC necessaire.

DEPLOIEMENT
    python scripts/deploy_watchdog.py   (genere le token + deploie)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import modal

APP_NAME = "murus-watchdog"
TARGET_APP = "murus-bot"

app = modal.App(APP_NAME)
lock = modal.Dict.from_name("murus-watchdog-lock", create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("modal", "fastapi[standard]")
    # embarque la source du bot : le watchdog la lance dans son propre conteneur
    .add_local_file(str(Path(__file__).resolve().parent / "modal_bot.py"), "/tmp/murus-src/scripts/modal_bot.py", copy=True)
    .add_local_file(str(Path(__file__).resolve().parent / "telegram_transcribe.py"), "/tmp/murus-src/scripts/telegram_transcribe.py", copy=True)
    .add_local_file(str(Path(__file__).resolve().parent / "normalize_timestamped.py"), "/tmp/murus-src/scripts/normalize_timestamped.py", copy=True)
    # modules F02 (le bot unifie les importe au demarrage)
    .add_local_file(str(Path(__file__).resolve().parent / "f02_bridge.py"), "/tmp/murus-src/scripts/f02_bridge.py", copy=True)
    .add_local_file(str(Path(__file__).resolve().parent.parent.parent / "F02_KROEGER" / "CODEBASE" / "f02_core.py"), "/tmp/murus-src/scripts/f02_core.py", copy=True)
    .add_local_file(str(Path(__file__).resolve().parent.parent.parent / "F02_KROEGER" / "CODEBASE" / "f02_github.py"), "/tmp/murus-src/scripts/f02_github.py", copy=True)
)

SECRET_KEYS = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_USER_ID", "MODAL_TOKEN_ID",
               "MODAL_TOKEN_SECRET", "WATCHDOG_TOKEN")

if modal.is_local():
    _secret = modal.Secret.from_dict({k: os.environ.get(k, "") for k in SECRET_KEYS})
else:
    _secret = modal.Secret.from_dict({})


@app.function(image=image, secrets=[_secret], timeout=300)
@modal.fastapi_endpoint(method="GET")
def watchdog(token: str = "", force: str = ""):
    if not token or token != os.environ.get("WATCHDOG_TOKEN", ""):
        return {"status": "unauthorized"}

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    listed = subprocess.run(
        [sys.executable, "-m", "modal", "app", "list", "--json"],
        capture_output=True, text=True, env=env, timeout=90,
    )
    try:
        apps = json.loads(listed.stdout)
    except Exception:
        apps = []

    active = [
        a for a in apps
        if a.get("description") == TARGET_APP
        and str(a.get("tasks", "0")) != "0"
    ]
    if active and force.lower() in ("1", "true", "yes"):
        for a in active:
            subprocess.run([sys.executable, "-m", "modal", "app", "stop", "-y", a["app_id"]],
                           env=env, capture_output=True, text=True, timeout=90)
        time.sleep(8)
        active = []
    if active:
        return {"status": "running", "app_id": active[0].get("app_id")}

    if not force:
        now = time.time()
        last = float(lock.get("last_start", 0) or 0)
        if now - last < 240:
            return {"status": "recently_started"}

    started = subprocess.run(
        [sys.executable, "-m", "modal", "run", "--detach",
         "scripts/modal_bot.py::run_bot"],
        cwd="/tmp/murus-src", env=env, capture_output=True, text=True, timeout=300,
    )
    if started.returncode != 0:
        return {"status": "start_error", "detail": (started.stdout + started.stderr)[-500:]}
    lock.put("last_start", time.time())
    return {"status": "started", "detail": started.stdout[-200:]}


if __name__ == "__main__":
    print("deploie via scripts/deploy_watchdog.py")
