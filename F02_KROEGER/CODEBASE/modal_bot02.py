#!/usr/bin/env python3
"""modal_bot02.py — F02 KROEGER : app Modal qui fait tourner le bot de decoupe.

Comme modal_bot.py de F01 : execute f02_bot.py en longue duree dans une
sandbox Modal. Le secret nomme `murus-telegram` fournit le token.

Deploiement :
    python -m modal deploy scripts/modal_bot02.py   (ou depuis CODEBASE)
    puis spawn run_bot.
"""
from __future__ import annotations

import os

import modal

APP_NAME = "murus-bot-clip"
HERE = os.path.dirname(os.path.abspath(__file__))
BOT_SECONDS = int(os.environ.get("BOT_SECONDS", str(24 * 3600)))

app = modal.App(APP_NAME)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("modal")
    .add_local_file(os.path.join(HERE, "f02_bot.py"), "/root/f02_bot.py", copy=True)
    .add_local_file(os.path.join(HERE, "f02_core.py"), "/root/f02_core.py", copy=True)
    .add_local_file(os.path.join(HERE, "f02_github.py"), "/root/f02_github.py", copy=True)
)

# secret nomme persistant (token Telegram + eventuellement GITHUB_TOKEN)
_secret = modal.Secret.from_name("murus-telegram")


@app.function(image=image, secrets=[_secret], timeout=BOT_SECONDS, scaledown_window=180)
def run_bot():
    import runpy
    runpy.run_path("/root/f02_bot.py", run_name="__main__")


if __name__ == "__main__":
    print("deploie via: modal deploy modal_bot02.py  puis run_bot.spawn()")
