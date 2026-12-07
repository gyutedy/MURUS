#!/usr/bin/env python3
"""modal_transcribe.py — service de transcription word-level sur Modal.

POURQUOI CE FICHIER
    Aujourd'hui la transcription passe par GitHub Actions : un runner telecharge
    la VOD, decoupe l'audio, l'envoie a Modal, recolle les morceaux. Toute la
    logique fragile vit cote runner. Ici, Modal fait TOUT : il telecharge la
    VOD, transcrit, formate pour le sous-titrage mot par mot. Rien en local.

CE QUE CA FAIT
    - entree : une URL de VOD (Twitch / YouTube)
    - yt-dlp extrait l'audio
    - faster-whisper transcrit en word-level
    - format_transcript.py nettoie et produit words/segments/cues/srt
    - sortie : un transcript JSON pret a graver, ecrit sur un Volume Modal

MODES
    transcribe_url(url, ...)   -> dict transcript (appel direct / test)
    fastapi_app                 -> endpoint HTTP (health + POST /transcribe)

DEPLOIEMENT
    modal deploy modal_transcribe.py
    (l'URL est affichee ; la mettre dans env du bot Telegram)

SECRETS — AUCUN dans ce fichier. Modal token hors repo :
    modal token set --token-id <id> --token-secret <secret>
"""
# NOTE : pas de `from __future__ import annotations` ici.
# FastAPI doit resoudre `request: Request` a l'execution ; avec les annotations
# differees, il ne le reconnait plus et traite `request` comme un parametre de
# requete (erreur 422).

import json
import os
import subprocess
import sys
from pathlib import Path

import modal

APP_NAME = "murus-transcribe"
VOLUME_NAME = "murus-transcripts"
MODEL_NAME = os.environ.get("WHISPER_MODEL", "medium")
GPU_TYPE = os.environ.get("WHISPER_GPU", "T4").strip()
MAX_AUDIO_MB = 1800  # ~30h audio AAC mono ; au-dela on refuse plutot que thrash

# Le formateur est embarque dans l'image pour rester identique en local et en CI.
HERE = Path(__file__).resolve().parent

_GPU_KWARGS = {} if GPU_TYPE.lower() in ("", "cpu", "none", "auto") else {"gpu": GPU_TYPE}


def _download_model():
    from faster_whisper import WhisperModel
    WhisperModel(MODEL_NAME, device="cpu", compute_type="int8")


image = (
    modal.Image.from_registry("nvidia/cuda:12.4.0-runtime-ubuntu22.04", add_python="3.11")
    .apt_install("ffmpeg", "nodejs", "npm")
    .pip_install(
        "faster-whisper==1.1.1",
        "yt-dlp[default]",
        "fastapi==0.115.0",
        "uvicorn[standard]==0.30.6",
        "python-multipart==0.0.20",
        "requests==2.32.3",
    )
    .run_function(_download_model, timeout=900)
    .env({"WHISPER_MODEL": MODEL_NAME, "WHISPER_GPU": GPU_TYPE or "cpu"})
    .add_local_file(str(HERE / "format_transcript.py"), "/root/format_transcript.py", copy=True)
)

app = modal.App(APP_NAME)
volume = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)

_model = None


def _get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        try:
            import ctranslate2
            device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:
            device = "cpu"
        compute = "float16" if device == "cuda" else "int8"
        _model = WhisperModel(MODEL_NAME, device=device, compute_type=compute)
    return _model


def _video_id(url: str) -> str:
    tail = str(url or "").rstrip("/").rsplit("/", 1)[-1]
    clean = "".join(ch for ch in tail if ch.isalnum())
    return clean or "vod"


def _probe_duration(path: Path) -> float | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=60,
        )
        return float(out.stdout.strip())
    except (ValueError, subprocess.SubprocessError):
        return None


def run_transcription(url: str, language: str = "en", model: str | None = None):
    """Telecharge, transcrit, formate. Fonction pure, testable en local.

    Rend le dict transcript tel que produit par format_transcript.py.
    """
    sys.path.insert(0, "/root")
    from format_transcript import format_transcript  # noqa: E402

    work = Path("/tmp/murus")
    work.mkdir(parents=True, exist_ok=True)
    vid = _video_id(url)
    audio = work / f"{vid}.m4a"

    print(f"[transcribe] yt-dlp {url}", flush=True)
    dl = subprocess.run(
        ["yt-dlp", "-f", "bestaudio[ext=m4a]/bestaudio", "--no-playlist",
         "--js-runtimes", "node",
         "--extractor-args", "youtube:player_client=tv,web_safari,android_vr",
         "--sleep-requests", "1",
         "-o", str(audio), url],
        capture_output=True, text=True, timeout=3600,
    )
    if dl.returncode != 0 or not audio.is_file():
        raise RuntimeError("yt-dlp a echoue : " + (dl.stderr or "")[-800:])

    size_mb = audio.stat().st_size / (1024 * 1024)
    if size_mb > MAX_AUDIO_MB:
        raise RuntimeError(f"audio trop volumineux ({size_mb:.0f} Mo > {MAX_AUDIO_MB})")

    duration = _probe_duration(audio)
    print(f"[transcribe] audio {size_mb:.0f} Mo, {duration}s — whisper {model or MODEL_NAME}", flush=True)

    hint = None
    if model:
        from faster_whisper import WhisperModel
        hint = WhisperModel(model, device="cpu", compute_type="int8")
    engine = hint or _get_model()

    segments_iter, info = engine.transcribe(
        str(audio), language=language or None, word_timestamps=True,
        beam_size=5, vad_filter=True,
    )
    raw_words, raw_segments = [], []
    for seg in segments_iter:
        raw_segments.append({"start": seg.start, "end": seg.end, "text": seg.text})
        for w in getattr(seg, "words", None) or []:
            raw_words.append({"word": w.word, "start": w.start, "end": w.end})

    return format_transcript(
        {"words": raw_words, "segments": raw_segments, "language": getattr(info, "language", language)},
        vod_url=url, vod_id=vid, language=language,
        duration_s=duration,
    )


def _split_audio(audio: Path, n: int, work: Path):
    """Decoupe l'audio en n morceaux egaux. Rend [(path, offset_s, duration_s)].

    Chaque morceau est re-encode pour etre lisible independamment ; l'offset
    permet de replacer les timestamps dans le temps global de la VOD.
    """
    total = _probe_duration(audio)
    if not total or n <= 1:
        return [(audio, 0.0, total or 0.0)]
    step = total / n
    chunks = []
    for i in range(n):
        start = i * step
        dur = step if i < n - 1 else (total - start)
        out = work / f"{audio.stem}_c{i:02d}.m4a"
        cmd = [
            "ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
            "-i", str(audio), "-vn", "-c:a", "aac", "-b:a", "96k", str(out),
        ]
        subprocess.run(cmd, capture_output=True, timeout=1800)
        if out.is_file() and out.stat().st_size > 0:
            chunks.append((out, start, dur))
    return chunks or [(audio, 0.0, total)]


def _transcribe_file(audio: Path, language: str, model: str | None, offset: float):
    """Transcrit un fichier, applique un offset global. Rend (words, segments, lang)."""
    hint = None
    if model:
        from faster_whisper import WhisperModel
        hint = WhisperModel(model, device="cpu", compute_type="int8")
    engine = hint or _get_model()
    segments_iter, info = engine.transcribe(
        str(audio), language=language or None, word_timestamps=True,
        beam_size=5, vad_filter=True,
    )
    raw_words, raw_segments = [], []
    for seg in segments_iter:
        raw_segments.append({"start": seg.start + offset, "end": seg.end + offset, "text": seg.text})
        for w in getattr(seg, "words", None) or []:
            raw_words.append({"word": w.word, "start": w.start + offset, "end": w.end + offset})
    return raw_words, raw_segments, getattr(info, "language", language)


@app.function(image=image, timeout=3600, scaledown_window=120, volumes={"/data": volume}, cpu=2.0, memory=4096, **_GPU_KWARGS)
def transcribe_chunk(chunk_path: str, offset: float, language: str = "en", model: str | None = None) -> dict:
    """Un morceau = un conteneur. Lit sur le Volume, transcrit, rend les mots decales."""
    import time as _t
    _t0 = _t.time()
    words, segments, lang = _transcribe_file(Path(chunk_path), language, model, offset)
    return {"words": words, "segments": segments, "language": lang,
            "compute_s": round(_t.time() - _t0, 1)}


def detect_platform(url: str) -> str:
    """youtube | twitch | kick | other, deduit du domaine."""
    u = (url or "").lower()
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    if "twitch.tv" in u:
        return "twitch"
    if "kick.com" in u:
        return "kick"
    return "other"


def ytdlp_args_for(url: str):
    """Arguments yt-dlp adaptes a la plateforme."""
    plat = detect_platform(url)
    base = ["-f", "bestaudio[ext=m4a]/bestaudio", "--no-playlist"]
    if plat == "youtube":
        base += ["--js-runtimes", "node",
                 "--extractor-args", "youtube:player_client=tv,web_safari,ios",
                 "--sleep-requests", "1"]
    elif plat == "kick":
        base += ["--extractor-args", "kick:force_html=false"]
    return base


def _core(audio: Path, vid: str, language: str, model: str | None, chunks: int, label: str) -> dict:
    """Coeur partage : decoupe si besoin, transcrit, formate, estime le cout."""
    import time as _t
    _start = _t.time()
    sys.path.insert(0, "/root")
    from format_transcript import format_transcript  # noqa: E402

    work = audio.parent
    duration = _probe_duration(audio)
    size_mb = audio.stat().st_size / (1024 * 1024)
    if size_mb > MAX_AUDIO_MB:
        raise RuntimeError(f"audio trop volumineux ({size_mb:.0f} Mo > {MAX_AUDIO_MB})")
    volume.commit()

    n = max(1, min(int(chunks or 1), 16))
    if n > 1 and duration and duration > 30:
        parts = _split_audio(audio, n, work)
        volume.commit()
        print(f"[{label}] {len(parts)} morceaux en parallele (audio {duration:.0f}s)", flush=True)
        results = list(transcribe_chunk.starmap(
            [(str(p), off, language, model) for (p, off, _d) in parts]
        ))
        raw_words, raw_segments, compute_s = [], [], 0.0
        for r in results:
            raw_words.extend(r["words"])
            raw_segments.extend(r["segments"])
            compute_s += float(r.get("compute_s") or 0.0)
        lang = next((r["language"] for r in results if r.get("language")), language)
    else:
        print(f"[{label}] 1 conteneur (audio {duration}s, whisper {model or MODEL_NAME})", flush=True)
        _c = _t.time()
        raw_words, raw_segments, lang = _transcribe_file(audio, language, model, 0.0)
        compute_s = round(_t.time() - _c, 1)

    result = format_transcript(
        {"words": raw_words, "segments": raw_segments, "language": lang},
        vod_url=label, vod_id=vid, language=language, duration_s=duration,
    )
    _elapsed = _t.time() - _start
    _containers = n if (n > 1 and duration and duration > 30) else 1
    result["metrics"] = {
        "wall_s": round(_elapsed, 1),
        "compute_s": round(compute_s or 0.0, 1),
        "containers": _containers,
        "cost_estimate_usd": round(((compute_s or _elapsed) / 3600.0) * 0.0473 * 2 * _containers, 5),
    }
    try:
        out = Path("/data") / f"{vid}_transcript.json"
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        volume.commit()
        result["saved_to"] = str(out)
    except Exception as exc:
        result["saved_to"] = ""
        result["save_error"] = str(exc)
    return result


@app.function(image=image, timeout=10800, scaledown_window=120, volumes={"/data": volume}, cpu=2.0, memory=4096, **_GPU_KWARGS)
def transcribe_url(url: str, language: str = "en", model: str | None = None, chunks: int = 1) -> dict:
    """Entree 1-3 : lien YouTube / Twitch / Kick."""
    vid = _video_id(url)
    work = Path("/data") / vid
    work.mkdir(parents=True, exist_ok=True)
    audio = work / f"{vid}.m4a"
    plat = detect_platform(url)
    print(f"[transcribe] yt-dlp ({plat}) {url}", flush=True)
    dl = subprocess.run(
        ["yt-dlp", *ytdlp_args_for(url), "-o", str(audio), url],
        capture_output=True, text=True, timeout=3600,
    )
    if dl.returncode != 0 or not audio.is_file():
        raise RuntimeError("yt-dlp a echoue (" + plat + ") : " + (dl.stderr or "")[-800:])
    return _core(audio, vid, language, model, chunks, url)


@app.function(image=image, timeout=10800, scaledown_window=120, volumes={"/data": volume}, cpu=2.0, memory=4096, **_GPU_KWARGS)
def transcribe_upload(data_b64: str, filename: str = "upload.m4a", language: str = "en", model: str | None = None, chunks: int = 1) -> dict:
    """Entree 4 : fichier audio/video fourni par l'operateur (base64)."""
    import base64
    vid = "upl_" + "".join(ch for ch in filename if ch.isalnum())[:40]
    work = Path("/data") / vid
    work.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix or ".m4a"
    raw = work / f"{vid}{ext}"
    raw.write_bytes(base64.b64decode(data_b64))
    audio = work / f"{vid}.m4a"
    # normalise en m4a mono (lisible par whisper et decoupable)
    subprocess.run(["ffmpeg", "-y", "-i", str(raw), "-vn", "-c:a", "aac", "-b:a", "96k", str(audio)],
                   capture_output=True, timeout=3600)
    if not audio.is_file():
        raise RuntimeError("conversion audio echouee (fichier illisible ?)")
    return _core(audio, vid, language, model, chunks, filename)


# ── Endpoint HTTP (optionnel : le bot Telegram peut appeler en local sans lui) ──

@app.function(image=image, scaledown_window=120, timeout=3600, volumes={"/data": volume}, **_GPU_KWARGS)
@modal.asgi_app()
def api():
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    web = FastAPI(title="MURUS transcription")

    @web.get("/")
    def health():
        return {"ok": True, "model": MODEL_NAME, "gpu": GPU_TYPE or "cpu", "schema": "dev11.caption.transcript.v1"}

    @web.post("/transcribe")
    async def transcribe(request: Request):
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "JSON invalide"}, status_code=400)
        url = str(body.get("url") or "").strip()
        if not url:
            return JSONResponse({"error": "champ 'url' manquant"}, status_code=400)
        language = str(body.get("language") or "en")
        try:
            chunks = int(body.get("chunks") or 1)
        except (TypeError, ValueError):
            chunks = 1
        try:
            # .remote.aio : execute dans un conteneur dedie (contexte sync),
            # ou le starmap parallele fonctionne. Un .local() heriterait du
            # contexte async de l'endpoint et casserait le starmap.
            result = await transcribe_url.remote.aio(url, language=language, model=None, chunks=chunks)
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=500)
        return result

    @web.post("/transcribe_file")
    async def transcribe_file(request: Request):
        """Entree 4 : fichier audio/video en base64 (JSON) -> transcript."""
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "JSON invalide"}, status_code=400)
        data_b64 = body.get("data_b64") or ""
        if not data_b64:
            return JSONResponse({"error": "champ 'data_b64' manquant"}, status_code=400)
        filename = str(body.get("filename") or "upload.m4a")
        language = str(body.get("language") or "en")
        try:
            chunks = int(body.get("chunks") or 1)
        except (TypeError, ValueError):
            chunks = 1
        try:
            result = await transcribe_upload.remote.aio(
                data_b64, filename=filename, language=language, model=None, chunks=chunks)
        except Exception as exc:
            return JSONResponse({"error": str(exc)}, status_code=500)
        return result

    return web


if __name__ == "__main__":
    # test local direct : python modal_transcribe.py <url>
    if len(sys.argv) > 1:
        print(json.dumps(run_transcription(sys.argv[1]), ensure_ascii=False, indent=2))
    else:
        print("usage: python modal_transcribe.py <vod_url>  (ou 'modal deploy modal_transcribe.py')")
