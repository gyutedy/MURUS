#!/usr/bin/env python3
"""modal_clip.py — F02 KROEGER : executeur Modal de decoupe.

Une app Modal `murus-clip` :
  - cut_one(task) : decoupe un clip (1 conteneur), heberge catbox, rend le resultat.
  - run_clips(payload, vod_url, ...) : valide le JSON et lance starmap (1 conteneur/clip).

Le bot (F02) appelle `run_clips.remote(...)`. Cout mesure et renvoye dans
result["metrics"] comme pour F01.

Deploiement :
    python -m modal deploy modal_clip.py
"""
from __future__ import annotations

import modal

APP_NAME = "murus-clip"
CPU_HOUR_COST = 0.0473   # $/core/heure (Modal, verifie)
CPU_CORES = 1.0
MEMORY_MB = 2048

app = modal.App(APP_NAME)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("ffmpeg")
    .pip_install("yt-dlp")
    .add_local_file("f02_core.py", "/root/f02_core.py", copy=True)
    .add_local_file("f02_clip.py", "/root/f02_clip.py", copy=True)
)


@app.function(image=image, timeout=3600, cpu=CPU_CORES, memory=MEMORY_MB)
def cut_one(task: dict) -> dict:
    """Un clip = un conteneur. Decoupe + heberge, rend le resultat + son cout."""
    import sys
    import time
    sys.path.insert(0, "/root")
    import f02_clip

    t0 = time.time()
    res = f02_clip.run_task(task, out_dir="/tmp/clips")
    compute_s = round(time.time() - t0, 1)
    cost = compute_s / 3600.0 * CPU_HOUR_COST * CPU_CORES
    res["compute_s"] = compute_s
    res["cost_estimate_usd"] = round(cost, 6)
    # on ne renvoie pas le chemin local (inutile cote client)
    res.pop("path", None)
    return res


@app.function(image=image, timeout=7200, cpu=CPU_CORES, memory=MEMORY_MB)
def run_clips(payload: dict, vod_url: str) -> dict:
    """Valide le JSON puis decoupe tous les clips en parallele (un conteneur/clip).

    payload : le JSON murus-v2-gemini (dict)
    vod_url : le lien VOD complet
    """
    import sys
    import time
    sys.path.insert(0, "/root")
    import f02_core

    t0 = time.time()
    tasks = f02_core.build_tasks(payload, vod_url)
    results = list(cut_one.starmap([(t,) for t in tasks]))

    compute_s = round(sum(r.get("compute_s", 0) for r in results), 1)
    total_cost = round(sum(r.get("cost_estimate_usd", 0) for r in results), 6)
    return {
        "engine": "modal",
        "vod_url": vod_url,
        "n_clips": len(results),
        "clips": results,
        "metrics": {
            "wall_s": round(time.time() - t0, 1),
            "compute_s": compute_s,
            "containers": len(results),
            "cost_estimate_usd": total_cost,
        },
    }
