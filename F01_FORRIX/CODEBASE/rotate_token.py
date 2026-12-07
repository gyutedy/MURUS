#!/usr/bin/env python3
"""rotate_token.py — rotation SURE des tokens de MURUS (meme workspace).

POURQUOI
    Un token ne doit jamais vivre eternellement : s'il fuit (copie dans un
    chat, un log, un commit), il faut le remplacer. Ce script fait la
    rotation proprement, SANS changer de workspace et SANS redemarrage
    silencieux : il VALIDE le nouveau token avant de toucher a quoi que ce
    soit, puis redeploie et confirme.

QUELS TOKENS
    1. TOKEN TELEGRAM (bot)   : TELEGRAM_BOT_TOKEN
       - cree/revoke dans @BotFather (/revoke puis nouveau token)
       - ce script le valide via getMe, puis redeploie le bot murus-bot.

    2. TOKEN WATCHDOG         : .watchdog_token (partage Modal <-> Cloudflare)
       - ce script en genere un neuf, redeploie le watchdog Modal,
         puis affiche les commandes wrangler pour mettre Cloudflare a jour.

USAGE
    # Rotation du token Telegram (le plus sensible) :
    TELEGRAM_BOT_TOKEN='123:NOUVEAU' python scripts/rotate_token.py --telegram

    # Rotation du token watchdog (Cloudflare) :
    python scripts/rotate_token.py --watchdog

    # Les deux :
    TELEGRAM_BOT_TOKEN='123:NOUVEAU' python scripts/rotate_token.py --all

SECURITE
    - refus de tourner sans token non vide ;
    - validation getMe AVANT tout redeploiement (on ne casse pas le bot
      avec un token mort) ;
    - aucune ecriture du token dans un fichier du repo ;
    - ne change PAS de workspace Modal (pas de MODAL_TOKEN_* touche).
"""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN_PATH = ROOT / ".watchdog_token"
WATCHDOG_APP = "scripts/modal_watchdog.py"
BOT_APP = "scripts/modal_bot.py"

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("PYTHONUTF8", "1")


def die(msg: str, code: int = 1):
    print("ERREUR :", msg, file=sys.stderr)
    raise SystemExit(code)


def validate_telegram(token: str) -> dict:
    """Appelle getMe. Leve si le token est invalide. Rend les infos du bot."""
    url = f"https://api.telegram.org/bot{token}/getMe"
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            data = json.load(r)
    except Exception as exc:
        die(f"token Telegram injoignable : {exc}")
    if not data.get("ok"):
        die(f"token Telegram refuse par l'API : {data.get('description', data)}")
    return data["result"]


def deploy(app_path: str, env: dict) -> None:
    """Deploie une app Modal (sans changer de workspace)."""
    print(f"  deploiement {app_path} ...")
    r = subprocess.run(
        [sys.executable, "-m", "modal", "deploy", app_path],
        cwd=str(ROOT), env=env, capture_output=True, text=True, errors="replace",
    )
    if r.returncode != 0:
        die(f"deploiement {app_path} echoue :\n{(r.stdout + r.stderr)[-800:]}")
    print(f"  {app_path} : OK")


def rotate_telegram(env: dict) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        die("TELEGRAM_BOT_TOKEN manquant. Ex : TELEGRAM_BOT_TOKEN='123:abc' python scripts/rotate_token.py --telegram")
    print("[1/3] validation du nouveau token Telegram (getMe)...")
    info = validate_telegram(token)
    print(f"      token valide -> @{info.get('username')} (id {info.get('id')})")
    print("[2/3] redeploiement du bot avec le nouveau token...")
    deploy(BOT_APP, env)
    print("[3/3] token Telegram tourne. Redemarre une instance si besoin :")
    print("      python scripts/launch_bot.py")


def rotate_watchdog(env: dict) -> None:
    print("[1/3] generation d'un nouveau token watchdog...")
    new_token = secrets.token_urlsafe(24)
    old = TOKEN_PATH.read_text(encoding="utf-8").strip() if TOKEN_PATH.is_file() else "(aucun)"
    TOKEN_PATH.write_text(new_token + "\n", encoding="utf-8")
    try:
        os.chmod(TOKEN_PATH, 0o600)
    except OSError:
        pass
    print(f"      nouveau token ecrit dans {TOKEN_PATH.name} (gitignore)")
    print("[2/3] redeploiement du watchdog Modal avec le nouveau token...")
    env = dict(env)
    env["WATCHDOG_TOKEN"] = new_token
    deploy(WATCHDOG_APP, env)
    print("[3/3] le watchdog Modal a le nouveau token.")
    if old and old != new_token:
        print("      ATTENTION : Cloudflare a encore l'ANCIEN token -> il sera refuse.")
    print()
    print("  Mets Cloudflare a jour (dans cloudflare/) :")
    print(f"    echo '{new_token}' | npx wrangler secret put WATCHDOG_TOKEN")
    print("    npx wrangler deploy")
    print()
    print("  Puis teste :")
    print(f"    curl -s 'https://natsudra479--murus-watchdog-watchdog.modal.run?token={new_token}'")


def main() -> int:
    args = sys.argv[1:]
    do_tg = "--telegram" in args or "--all" in args
    do_wd = "--watchdog" in args or "--all" in args
    if not (do_tg or do_wd):
        print(__doc__)
        return 2
    env = os.environ.copy()
    if do_tg:
        rotate_telegram(env)
    if do_wd:
        if do_tg:
            print()
        rotate_watchdog(env)
    print("\nRotation terminee.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
