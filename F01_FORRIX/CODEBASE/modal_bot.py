#!/usr/bin/env python3
"""modal_bot.py — le pont Telegram tourne DANS une sandbox Modal.

Pourquoi : le bot ne doit pas dependre du PC. Cette app execute
telegram_transcribe.py en longue duree. Elle appelle le service
`murus-transcribe` (deja deploye) pour la transcription.

Deploiement / lancement :
    python scripts/modal_bot.py            # lance une session detachee
    python scripts/modal_bot.py --stop     # arrete l'app

Secrets lus depuis l'environnement au lancement local :
    TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_USER_ID
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import modal

HERE = Path(__file__).resolve().parent
APP_NAME = "murus-bot"
BOT_SECONDS = int(os.environ.get("BOT_SECONDS", str(24 * 3600)))

app = modal.App(APP_NAME)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("modal")
    .add_local_file(str(HERE / "telegram_transcribe.py"), "/root/telegram_transcribe.py", copy=True)
    .add_local_file(str(HERE / "normalize_timestamped.py"), "/root/normalize_timestamped.py", copy=True)
    # F02 KROEGER : pont + coeurs partages (le bot sert les deux fregates)
    .add_local_file(str(HERE / "f02_bridge.py"), "/root/f02_bridge.py", copy=True)
    .add_local_file(str(HERE.parent.parent / "F02_KROEGER" / "CODEBASE" / "f02_core.py"), "/root/f02_core.py", copy=True)
    .add_local_file(str(HERE.parent.parent / "F02_KROEGER" / "CODEBASE" / "f02_github.py"), "/root/f02_github.py", copy=True)
)

# Secret nomme persistant "murus-telegram" (cree une fois via modal secret create).
# On le reference par nom : il survit aux redeploiements et aux respawns.
_secret = modal.Secret.from_name("murus-telegram")


@app.function(image=image, secrets=[_secret], timeout=BOT_SECONDS, scaledown_window=180)
def run_bot():
    import runpy
    runpy.run_path("/root/telegram_transcribe.py", run_name="__main__")


def main():
    if "--stop" in sys.argv:
        app.stop()
        print("app arretee")
        return 0
    if not os.environ.get("TELEGRAM_BOT_TOKEN"):
        print("TELEGRAM_BOT_TOKEN manquant dans l'environnement")
        return 2
    call = run_bot.spawn()
    print("bot lance (detache), call id:", call.object_id)
    print("il tourne dans le cloud; le PC peut s'eteindre.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
