#!/usr/bin/env python3
"""deploy_all.py — deploie TOUTE la flotte MURUS, portable sur n'importe quel compte.

POURQUOI
    Rendre MURUS redeployable sur un compte Modal neuf en une commande.
    Aucune URL de workspace n'est codee en dur : le script deploye les apps,
    puis lit le vrai URL du serveur de fichiers et l'ecrit dans le Dict
    `murus-config` que les autres apps consomment.

ORDRE
    1. secret `murus-telegram` (si TELEGRAM_BOT_TOKEN dans l'env)
    2. murus-files      (serveur de liens clips)
    3. murus-transcribe (F01 transcription)
    4. murus-clip       (F02 decoupe)
    5. murus-bot        (bot unifie F01+F02)
    6. murus-watchdog   (relance 24/7)
    7. ecrit files_upload/files_dl dans le Dict murus-config

USAGE
    # local (lit ~/.modal.toml)
    python deploy_all.py

    # CI (GitHub Actions) : lire le token depuis l'environnement
    MODAL_TOKEN_ID=ak-... MODAL_TOKEN_SECRET=as-... python deploy_all.py

    # secrets optionnels (creation du secret murus-telegram)
    TELEGRAM_BOT_TOKEN=... TELEGRAM_ALLOWED_USER_ID=... GITHUB_TOKEN=... python deploy_all.py

ENV
    MURUS_REPO        (defaut gyutedy/MURUS)
"""
from __future__ import annotations

import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
F01 = ROOT / "F01_FORRIX" / "CODEBASE"
F02 = ROOT / "F02_KROEGER" / "CODEBASE"

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("PYTHONUTF8", "1")
# Par defaut CPU (T4 exige une carte bancaire). Surchargeable : WHISPER_GPU=T4
os.environ.setdefault("WHISPER_GPU", "cpu")


def run(cmd, cwd):
    print(f"  $ {' '.join(cmd)}")
    r = subprocess.run(cmd, cwd=str(cwd), env=os.environ, capture_output=True, text=True, errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode != 0:
        print(out[-1500:])
        raise SystemExit(f"ECHEC : {cmd[-1]}")
    # extraire une eventuelle URL *.modal.run
    m = re.search(r"https://[a-z0-9-]+--[a-z0-9-]+\.[a-z0-9-]+\.modal\.run", out)
    return m.group(0) if m else None


def ensure_secret():
    """Cree/maj le secret murus-telegram si les valeurs sont fournies."""
    tg = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    allowed = os.environ.get("TELEGRAM_ALLOWED_USER_ID", "").strip()
    if not tg or not allowed:
        print("[secret] TELEGRAM_BOT_TOKEN/ALLOWED absents -> on suppose 'murus-telegram' deja cree.")
        return
    kv = [f"TELEGRAM_BOT_TOKEN={tg}", f"TELEGRAM_ALLOWED_USER_ID={allowed}"]
    gh = os.environ.get("GITHUB_TOKEN", "").strip()
    # NE PAS ecraser un PAT durable par un token Actions ephemere (ghs_...) :
    # dans GitHub Actions, GITHUB_TOKEN = token temporaire qui expire apres le
    # run. L'ecrire dans le secret casserait /token et /deploy ensuite.
    if gh and not gh.startswith("ghs_"):
        kv.append(f"GITHUB_TOKEN={gh}")
    kv.append(f"GITHUB_REPO={os.environ.get('MURUS_REPO', 'gyutedy/MURUS')}")
    print("[secret] creation/maj murus-telegram")
    run([sys.executable, "-m", "modal", "secret", "create", "murus-telegram", "--force", *kv], ROOT)


def watchdog_token():
    path = ROOT / ".watchdog_token"
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    tok = secrets.token_urlsafe(24)
    path.write_text(tok + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return tok


def _legacy_watchdog_unused():
    """Conserve pour compat ; le watchdog Cloudflare a ete supprime (webhook)."""
    return watchdog_token()


def set_files_config(upload_url: str, dl_base: str):
    """Ecrit les URLs du serveur de fichiers dans le Dict murus-config."""
    import modal
    cfg = modal.Dict.from_name("murus-config", create_if_missing=True)
    cfg.put("files_upload", upload_url)
    cfg.put("files_dl", dl_base)
    print(f"[config] files_upload = {upload_url}")
    print(f"[config] files_dl     = {dl_base}")


def main() -> int:
    print("=== MURUS · deploiement complet ===\n")

    ensure_secret()

    print("[1/6] murus-files")
    files_url = run([sys.executable, "-m", "modal", "deploy", "modal_files.py"], F02)
    if not files_url:
        # reconstruire depuis le workspace si la sortie ne l'a pas donne
        print("  (URL non captee, tentative via Function.get_web_url)")
        import modal
        files_url = modal.Function.from_name("murus-files", "api").get_web_url()
    print(f"  -> {files_url}")
    # l'ASGI app expose /upload et /dl/<nom>
    base = files_url.rstrip("/")
    set_files_config(base + "/upload", base + "/dl/")

    print("[2/6] murus-transcribe (F01)")
    run([sys.executable, "-m", "modal", "deploy", "modal_transcribe.py"], F01)

    print("[3/6] murus-clip (F02)")
    run([sys.executable, "-m", "modal", "deploy", "modal_clip.py"], F02)

    print("[4/6] murus-bot-web (webhook, F01+F02 — pas de polling 24/7)")
    web_url = run([sys.executable, "-m", "modal", "deploy", "modal_bot_web.py"], F01)
    if not web_url:
        import modal
        web_url = modal.Function.from_name("murus-bot-web", "webhook").get_web_url()
    print(f"  -> {web_url}")

    # pose le webhook via une fonction Modal (le token y est deja)
    import modal as _modal
    try:
        info = _modal.Function.from_name("murus-bot-web", "register_webhook").remote()
        print("  register_webhook ->", info)
    except Exception as exc:
        print("  register_webhook ECHEC :", str(exc)[:200])
        print("  (pose manuelle : setWebhook avec l'URL + /tg)")

    print("[5/6] watchdog Cloudflare : SUPPRIME (plus necessaire en webhook)")
    print("[6/6] termine — le bot repond via webhook, cout nul quand inactif")

    print("\n=== TERMINE ===")
    print("Le bot est en mode WEBHOOK : Telegram appelle l'endpoint a chaque message.")
    print("Cout quand inactif : ~0 $. Plus de conteneur 24/7.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
