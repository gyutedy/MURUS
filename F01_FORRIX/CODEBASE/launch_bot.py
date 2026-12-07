#!/usr/bin/env python3
"""launch_bot.py — lance le pont Telegram DANS une sandbox Modal, detachee.

POURQUOI
    Le bot ne doit pas dependre du PC. Ce script deploie une app Modal qui
    execute telegram_transcribe.py en longue duree. On lance une fois, le bot
    vit dans le cloud. Le PC peut s'eteindre.

USAGE
    python scripts/launch_bot.py            # lance/relance la sandbox
    python scripts/launch_bot.py --stop     # arrete

SECRETS lus depuis l'environnement (jamais dans le code) :
    TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_USER_ID
    plus ceux de Modal deja configures (modal token set).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import modal

HERE = Path(__file__).resolve().parent
APP_NAME = "murus-telegram-bot"

app = modal.App(APP_NAME)

image = (
    modal.Image.from_registry("nvidia/cuda:12.4.0-runtime-ubuntu22.04", add_python="3.11")
    .apt_install("ffmpeg")
    .pip_install(
        "faster-whisper==1.1.1",
        "yt-dlp",
        "fastapi==0.115.0",
        "python-multipart==0.0.20",
        "requests==2.32.3",
    )
    # on embarque les deux scripts : le bot importe modal_transcribe en local
    .add_local_file(str(HERE / "modal_transcribe.py"), "/root/modal_transcribe.py", copy=True)
    .add_local_file(str(HERE / "format_transcript.py"), "/root/format_transcript.py", copy=True)
    .add_local_file(str(HERE / "telegram_transcribe.py"), "/root/telegram_transcribe.py", copy=True)
)

# Le bot tourne en continu : longue duree, pas de scaledown pendant l'activite.
BOT_SECONDS = int(os.environ.get("BOT_SECONDS", "86400"))


@app.function(image=image, timeout=BOT_SECONDS, scaledown_window=180)
def run_bot():
    import runpy
    runpy.run_path("/root/telegram_transcribe.py", run_name="__main__")


@app.function(image=image, timeout=3600)
def transcribe_remote(url: str, language: str = "en"):
    import sys
    sys.path.insert(0, "/root")
    from modal_transcribe import run_transcription
    return run_transcription(url, language=language)


def main():
    if "--stop" in sys.argv:
        print("Arret : ferme la sandbox depuis le dashboard Modal, ou attends le timeout.")
        return 0
    missing = [k for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_USER_ID") if not os.environ.get(k)]
    if missing:
        print("Secrets manquants dans l'environnement :", ", ".join(missing))
        return 2
    print("Lancement du bot Telegram dans une sandbox Modal (detache)…")
    # spawn laisse le bot vivre cote cloud sans garder le client attache
    call = run_bot.spawn()
    print("Sandbox lancee, id:", call.object_id)
    print("Le bot vit dans le cloud. Ton PC peut s'eteindre.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
