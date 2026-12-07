#!/usr/bin/env python3
"""deploy_watchdog.py — deploie le watchdog Modal + donne les cles Cloudflare.

Usage :
    export TELEGRAM_BOT_TOKEN=...
    export TELEGRAM_ALLOWED_USER_ID=...
    python scripts/deploy_watchdog.py

Il genere (ou relit) .watchdog_token, deploie modal_watchdog.py, et affiche
WATCHDOG_URL + WATCHDOG_TOKEN a coller dans Cloudflare.
"""
from __future__ import annotations

import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN_PATH = ROOT / ".watchdog_token"

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("PYTHONUTF8", "1")

if not os.environ.get("TELEGRAM_BOT_TOKEN") or not os.environ.get("TELEGRAM_ALLOWED_USER_ID"):
    print("Definis TELEGRAM_BOT_TOKEN et TELEGRAM_ALLOWED_USER_ID avant.", file=sys.stderr)
    raise SystemExit(1)

if TOKEN_PATH.is_file():
    watchdog_token = TOKEN_PATH.read_text(encoding="utf-8").strip()
else:
    watchdog_token = secrets.token_urlsafe(24)
    TOKEN_PATH.write_text(watchdog_token + "\n", encoding="utf-8")
    try:
        os.chmod(TOKEN_PATH, 0o600)
    except OSError:
        pass

os.environ["WATCHDOG_TOKEN"] = watchdog_token

result = subprocess.run(
    [sys.executable, "-m", "modal", "deploy", "scripts/modal_watchdog.py"],
    cwd=str(ROOT), env=os.environ,
)
if result.returncode != 0:
    raise SystemExit(result.returncode)

print()
print("WATCHDOG_TOKEN =", watchdog_token)
print("WATCHDOG_URL   = https://<workspace>--murus-watchdog-watchdog.modal.run  (voir sortie ci-dessus)")
print()
print("Cloudflare :")
print("  cd cloudflare")
print("  wrangler secret put WATCHDOG_URL")
print("  wrangler secret put WATCHDOG_TOKEN")
print("  wrangler deploy")
