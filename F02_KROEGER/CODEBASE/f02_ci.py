#!/usr/bin/env python3
"""f02_ci.py — F02 KROEGER : runner GitHub Actions (1 clip par job).

Appele par le workflow Matrix. Recoit le clip (JSON sur argv), la VOD et le
chat Telegram. Decoupe, heberge sur catbox, envoie le fichier + le lien sur
Telegram, et ecrit un resume JSON pour l'artefact.

Usage :
    python f02_ci.py '<clip_json>' '<vod_url>' '<telegram_chat>'
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import f02_clip  # noqa: E402

TELEGRAM_API = "https://api.telegram.org/bot"


def send_video(token: str, chat_id: str, path: str, caption: str) -> bool:
    import urllib.request
    if not token or not chat_id or not os.path.isfile(path):
        return False
    boundary = "----f02ci7f3a"
    with open(path, "rb") as fh:
        blob = fh.read()
    parts = []

    def field(name, value):
        parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n").encode())

    field("chat_id", chat_id)
    field("caption", caption[:1000])
    field("supports_streaming", "true")
    parts.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"video\"; "
                  f"filename=\"{os.path.basename(path)}\"\r\nContent-Type: video/mp4\r\n\r\n").encode())
    body = b"".join(parts) + blob + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{TELEGRAM_API}{token}/sendVideo", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.load(resp).get("ok", False)
    except Exception as exc:
        print("[tg] envoi video echoue:", exc, file=sys.stderr)
        return False


def send_text(token: str, chat_id: str, text: str) -> bool:
    import urllib.request
    if not token or not chat_id:
        return False
    payload = json.dumps({"chat_id": chat_id, "text": text[:4000],
                          "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(f"{TELEGRAM_API}{token}/sendMessage", data=payload,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp).get("ok", False)
    except Exception as exc:
        print("[tg] envoi texte echoue:", exc, file=sys.stderr)
        return False


def main():
    if len(sys.argv) < 4:
        print("usage: f02_ci.py '<clip_json>' '<vod_url>' '<telegram_chat>'", file=sys.stderr)
        return 2
    clip = json.loads(sys.argv[1])
    vod_url = sys.argv[2]
    chat = sys.argv[3]
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")

    task = {
        "clip_id": clip["clip_id"],
        "rank": clip.get("rank"),
        "vod_url": vod_url,
        "start": float(clip["start"]),
        "end": float(clip["end"]),
        "out_name": f"{clip['clip_id']}.mp4",
        "title_en": clip.get("title_en", ""),
        "title_fr": clip.get("title_fr", ""),
    }
    out_dir = os.path.join(os.getcwd(), "out")
    os.makedirs(out_dir, exist_ok=True)

    result = f02_clip.run_task(task, out_dir=out_dir)

    caption = f"{task['clip_id']} · rank {task['rank']}\n{task['title_en']}\n{task['title_fr']}"
    sent = send_video(token, chat, result["path"], caption)
    if sent:
        send_text(token, chat, f"🔗 {task['clip_id']} — lien direct:\n{result['url']}")
    else:
        # si l'envoi fichier echoue, on envoie au moins le lien
        send_text(token, chat, f"{task['clip_id']} ({result['size_mb']} Mo)\n🔗 {result['url']}")

    # resume pour l'artefact
    summary = {k: v for k, v in result.items() if k != "path"}
    summary["sent_to_telegram"] = sent
    with open(os.path.join(out_dir, f"{task['clip_id']}.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
