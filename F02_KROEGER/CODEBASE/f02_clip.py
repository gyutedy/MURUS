#!/usr/bin/env python3
"""f02_clip.py — F02 KROEGER : decoupe d'UN clip + hebergement (serveur Modal).

PURPOSE
    Fonction partagee par les deux executeurs (Modal et GitHub) : prend une
    tache de decoupe (vod_url, start, end), telecharge SEULEMENT le segment,
    coupe avec ffmpeg (-c copy), puis heberge le resultat sur notre serveur
    de fichiers Modal (modal_files.py).

    Ne JAMAIS telecharger la VOD entiere : --download-sections ne prend que
    le morceau [start, end].

USAGE CLI (pour test local)
    python f02_clip.py <vod_url> <start> <end> <out.mp4>
"""
from __future__ import annotations

import os
import subprocess
import tempfile

# Hebergement des clips : serveur Modal (modal_files.py).
# Portable : les URLs viennent de (1) l'env, (2) le Dict "murus-config"
# (pose au deploiement par deploy_all.py), (3) un fallback vide (erreur claire
# si rien n'est configure, plutot qu'une URL d'un autre compte).
def _files_endpoints():
    up = os.environ.get("MURUS_FILES_UPLOAD", "").strip()
    dl = os.environ.get("MURUS_FILES_DL", "").strip()
    if up and dl:
        return up, dl
    try:
        import modal
        cfg = modal.Dict.from_name("murus-config", create_if_missing=False)
        up = up or (cfg.get("files_upload") or "")
        dl = dl or (cfg.get("files_dl") or "")
    except Exception:
        pass
    if not up or not dl:
        raise RuntimeError(
            "serveur de fichiers non configure : lance deploy_all.py "
            "(ou definis MURUS_FILES_UPLOAD / MURUS_FILES_DL)"
        )
    return up, dl


UPLOAD_MAX_MB = 500   # notre propre volume, large


def _fmt_ts(sec: float) -> str:
    """Secondes -> HH:MM:SS.mmm pour --download-sections."""
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def download_section(vod_url: str, start: float, end: float, out_path: str,
                     workdir: str | None = None) -> str:
    """Telecharge UNIQUEMENT [start, end] de la VOD. Rend le chemin du fichier."""
    workdir = workdir or tempfile.mkdtemp(prefix="f02dl_")
    section = f"*{_fmt_ts(start)}-{_fmt_ts(end)}"
    tmpl = os.path.join(workdir, "seg.%(ext)s")
    cmd = [
        "yt-dlp",
        "--download-sections", section,
        "--force-keyframes-at-cuts",
        "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        "--no-playlist",
        "--merge-output-format", "mp4",
        "-o", tmpl,
        vod_url,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if r.returncode != 0:
        raise RuntimeError("yt-dlp a echoue : " + (r.stderr or "")[-800:])
    # trouver le fichier produit
    for fn in os.listdir(workdir):
        if fn.startswith("seg."):
            return os.path.join(workdir, fn)
    raise RuntimeError("segment introuvable apres telechargement")


def cut_clip(seg_path: str, start: float, end: float, out_path: str) -> str:
    """Coupe exactement [start, end] du segment telecharge, en -c copy.

    Comme --download-sections a deja isole le segment, la duree du fichier
    recu vaut ~= (end-start). On force la duree cible pour etre precis.
    """
    dur = max(0.1, end - start)
    cmd = [
        "ffmpeg", "-y", "-i", seg_path,
        "-t", f"{dur:.3f}",
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        out_path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not os.path.isfile(out_path):
        raise RuntimeError("ffmpeg a echoue : " + (r.stderr or "")[-800:])
    return out_path


def _ffmpeg_reencode(src: str, dst: str) -> str:
    """Re-encode pour reduire sous la limite d'upload (dernier recours)."""
    cmd = [
        "ffmpeg", "-y", "-i", src,
        "-vf", "scale=-2:720",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
        "-c:a", "aac", "-b:a", "96k",
        dst,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not os.path.isfile(dst):
        raise RuntimeError("re-encode a echoue : " + (r.stderr or "")[-800:])
    return dst


def upload_files(path: str) -> str:
    """Heberge le fichier sur le serveur Modal (modal_files.py). Rend le lien direct.

    Upload multipart vers /upload, puis lien = FILES_DL_BASE + nom.
    """
    import json as _json
    import os as _os
    import urllib.request
    files_upload, files_dl = _files_endpoints()
    size_mb = _os.path.getsize(path) / (1024 * 1024)
    if size_mb > UPLOAD_MAX_MB:
        raise RuntimeError(f"fichier {size_mb:.0f} Mo > limite {UPLOAD_MAX_MB} Mo")
    name = _os.path.basename(path)
    boundary = "----f02files7f3a"
    with open(path, "rb") as fh:
        blob = fh.read()
    head = (
        f"--{boundary}\r\n"
        f"Content-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
        f"Content-Type: video/mp4\r\n\r\n"
    ).encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(files_upload, data=head + blob + tail, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "User-Agent": "murus/1",
    })
    with urllib.request.urlopen(req, timeout=600) as resp:
        data = _json.load(resp)
    fid = data.get("id") or name
    return files_dl.rstrip("/") + "/" + fid


def run_task(task: dict, out_dir: str, workdir: str | None = None) -> dict:
    """Execute une tache complete : download-section -> cut -> upload serveur Modal.

    task : {clip_id, vod_url, start, end, ...}
    Rend : {clip_id, path, url, size_mb, ...}
    """
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, task.get("out_name", f"{task['clip_id']}.mp4"))
    seg = download_section(task["vod_url"], task["start"], task["end"], out_path, workdir)
    cut_clip(seg, task["start"], task["end"], out_path)
    # si trop gros pour l'upload -> re-encode
    if os.path.getsize(out_path) / (1024 * 1024) > UPLOAD_MAX_MB:
        small = os.path.join(out_dir, "small_" + os.path.basename(out_path))
        _ffmpeg_reencode(out_path, small)
        os.replace(small, out_path)
    url = upload_files(out_path)
    size_mb = round(os.path.getsize(out_path) / (1024 * 1024), 2)
    return {
        "clip_id": task["clip_id"],
        "rank": task.get("rank"),
        "path": out_path,
        "url": url,
        "size_mb": size_mb,
        "start": task["start"],
        "end": task["end"],
        "title_en": task.get("title_en", ""),
        "title_fr": task.get("title_fr", ""),
    }


if __name__ == "__main__":
    import json
    import sys
    if len(sys.argv) < 5:
        print("usage: python f02_clip.py <vod_url> <start> <end> <out.mp4>", file=sys.stderr)
        raise SystemExit(2)
    url, s, e, out = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
    res = run_task({"clip_id": "TEST", "vod_url": url, "start": s, "end": e,
                    "out_name": os.path.basename(out), "rank": 1}, os.path.dirname(out) or ".")
    print(json.dumps(res, ensure_ascii=False, indent=2))
