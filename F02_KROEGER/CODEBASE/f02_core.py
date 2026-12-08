#!/usr/bin/env python3
"""f02_core.py — F02 KROEGER : coeur de la decoupe de clips.

PURPOSE
    Lit le JSON de decoupe (schema `murus-v2-gemini`, produit par le pipeline
    externe), le valide, et rend une liste de taches de decoupe pretes pour
    l'executeur (Modal ou GitHub).

    Ce module NE fait PAS de ffmpeg : il ne fait que lire, valider, planifier.
    La decoupe reelle est dans f02_clip.py (Modal) et clip.yml (GitHub).

CONTRAT D'ENTREE (voir CONTRAT_F02.md)
    {
      "schema_version": "murus-v2-gemini",
      "source": {"vod_id": "...", "total_vod_duration_s": 5623.5},
      "clips": [
        {"clip_id": "CLIP_01", "rank": 1,
         "segment": {"in": 1503.82, "out": 1521.4, "duration_s": 17.58},
         "metadata": {"title_en_us": "..."},
         "fr_control": {"title": "..."}}
      ]
    }
"""
from __future__ import annotations

import json
import re

SCHEMA = "murus-v2-gemini"
MIN_CLIP_S = 1.0          # garde-fou absolu (le producteur garantit >=15s)
VOD_ID_RE = re.compile(r"videos/(\d+)")


class ClipError(ValueError):
    pass


def parse(payload):
    """Accepte un dict ou une chaine JSON. Rend le dict valide."""
    if isinstance(payload, (str, bytes)):
        try:
            payload = json.loads(payload)
        except Exception as exc:
            raise ClipError(f"JSON illisible : {exc}")
    if not isinstance(payload, dict):
        raise ClipError("JSON attendu (objet), recu : " + type(payload).__name__)
    return payload


def vod_id_from_url(url):
    """Extrait l'id numerique d'une URL Twitch/Kick. None si introuvable."""
    m = VOD_ID_RE.search(url or "")
    return m.group(1) if m else None


def validate(payload, vod_url):
    """Valide la coherence JSON <-> lien. Leve ClipError si invalide.

    Rend un dict normalise :
      {vod_id, total_s, clips: [{clip_id, rank, start, end, dur, title_en, title_fr}]}
    """
    p = parse(payload)
    src = p.get("source") or {}
    total_s = src.get("total_vod_duration_s")
    json_vod_id = str(src.get("vod_id") or "").strip()

    # garde-fou : le vod_id du JSON doit coller au lien
    url_vod_id = vod_id_from_url(vod_url)
    if json_vod_id and url_vod_id and json_vod_id != url_vod_id:
        raise ClipError(
            f"vod_id incoherent : JSON={json_vod_id} lien={url_vod_id}"
        )

    raw_clips = p.get("clips")
    if not isinstance(raw_clips, list) or not raw_clips:
        raise ClipError("aucun clip dans le JSON")

    clips = []
    seen = set()
    for i, c in enumerate(raw_clips):
        seg = c.get("segment") or {}
        try:
            start = float(seg.get("in"))
            end = float(seg.get("out"))
        except (TypeError, ValueError):
            raise ClipError(f"clip #{i} : segment.in/out invalides")
        if end <= start:
            raise ClipError(f"clip #{i} : out <= in ({start} >= {end})")
        dur = end - start
        if dur < MIN_CLIP_S:
            raise ClipError(f"clip #{i} : duree {dur:.1f}s < {MIN_CLIP_S}s")
        if isinstance(total_s, (int, float)) and end > total_s + 1.0:
            raise ClipError(
                f"clip #{i} : out={end:.1f}s depasse la duree VOD {total_s:.1f}s"
            )
        cid = str(c.get("clip_id") or f"CLIP_{i + 1:02d}")
        if cid in seen:
            raise ClipError(f"clip_id duplique : {cid}")
        seen.add(cid)
        try:
            rank = int(c.get("rank") or i + 1)
        except (TypeError, ValueError):
            rank = i + 1
        meta = c.get("metadata") or {}
        frc = c.get("fr_control") or {}
        clips.append({
            "clip_id": cid,
            "rank": rank,
            "start": round(start, 3),
            "end": round(end, 3),
            "dur": round(dur, 3),
            "title_en": (meta.get("title_en_us") or "").strip(),
            "title_fr": (frc.get("title") or "").strip(),
        })

    clips.sort(key=lambda x: x["rank"])
    return {
        "vod_id": json_vod_id or (url_vod_id or ""),
        "total_s": total_s,
        "clips": clips,
    }


def build_tasks(payload, vod_url):
    """Rend la liste des taches de decoupe (une par clip), ordonnee par rank.

    Chaque tache : {clip_id, rank, start, end, dur, vod_url, out_name, title_en, title_fr}
    """
    data = validate(payload, vod_url)
    tasks = []
    for c in data["clips"]:
        tasks.append({
            "clip_id": c["clip_id"],
            "rank": c["rank"],
            "start": c["start"],
            "end": c["end"],
            "dur": c["dur"],
            "vod_url": vod_url,
            "out_name": f"{c['clip_id']}.mp4",
            "title_en": c["title_en"],
            "title_fr": c["title_fr"],
        })
    return tasks


if __name__ == "__main__":
    import sys
    raw = sys.stdin.read()
    url = sys.argv[1] if len(sys.argv) > 1 else "https://www.twitch.tv/videos/2949431461"
    tasks = build_tasks(raw, url)
    print(json.dumps(tasks, ensure_ascii=False, indent=2))
    print(f"\n{len(tasks)} taches pretes.", file=sys.stderr)
