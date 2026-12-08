#!/usr/bin/env python3
"""transcript_export.py — exporte un transcript en formes FACILES A COLLER.

POURQUOI CE FICHIER
    Le cerveau (`murus-clip-cerveau`) tourne DANS Gemini (chat) et ne peut pas
    lire un fichier JSON attache : il faut lui COLLER le texte des mots.
    Le transcript complet d'une VOD de 90 min pese ~1,3 Mo (indent) -> illisible
    / tronque. On propose deux formes :

    1. ULTRA  : JSON minimal `words` = [[mot, start_centiemes, end_centiemes]]
                ~290 Ko pour 11k mots (4x plus petit que le complet). A attacher
                en fichier .json leger.
    2. SLICES : decoupe en tranches temporelles (ex. par 15 min), chacune un
                petit texte `mot start end` (start/end en secondes), facile a
                coller une par une dans le chat.

    Les timestamps ULTRA sont en CENTIEMES de seconde (entiers) : /100 pour des
    secondes. Les SLICES sont en secondes reelles (2 decimales) pour rester
    lisibles par le cerveau sans conversion.
"""
from __future__ import annotations

import json


def ultra(result: dict) -> dict:
    """Forme ULTRA-compacte : words -> [[mot, start*100, end*100], ...]."""
    words = result.get("words") or []
    return {
        "schema_version": result.get("schema_version", "dev11.caption.transcript.v1"),
        "vod_id": result.get("vod_id", ""),
        "language": result.get("language", "en"),
        "duration_s": result.get("duration_s"),
        "total_words": len(words),
        "word_level_timestamps_available": True,
        "_unit": "centiemes de seconde (diviser par 100 pour des secondes)",
        "words": [[w["word"], round(float(w["start"]) * 100), round(float(w["end"]) * 100)]
                  for w in words],
    }


def ultra_json(result: dict) -> str:
    return json.dumps(ultra(result), ensure_ascii=False, separators=(",", ":"))


def slices(result: dict, window_s: float = 900.0):
    """Decoupe en tranches de `window_s` secondes.

    Rend une liste de dicts :
      {index, start, end, n_words, text}
    `text` = une ligne par mot : "<mot> <start> <end>" (secondes, 2 decimales).
    """
    words = result.get("words") or []
    if not words:
        return []
    total = float(result.get("duration_s") or words[-1]["end"])
    n = max(1, int((total + window_s - 1) // window_s))
    buckets = [[] for _ in range(n)]
    for w in words:
        idx = min(int(float(w["start"]) // window_s), n - 1)
        buckets[idx].append(w)
    out = []
    for i, bucket in enumerate(buckets):
        if not bucket:
            continue
        lines = "\n".join(f"{w['word']} {float(w['start']):.2f} {float(w['end']):.2f}"
                          for w in bucket)
        out.append({
            "index": i + 1,
            "start": round(float(bucket[0]["start"]), 2),
            "end": round(float(bucket[-1]["end"]), 2),
            "n_words": len(bucket),
            "text": lines,
        })
    return out


if __name__ == "__main__":
    import sys
    d = json.load(sys.stdin)
    print(ultra_json(d)[:200], "...")
    sl = slices(d)
    print(f"{len(sl)} tranches")
    for s in sl:
        print(f"  #{s['index']} {s['start']:.0f}-{s['end']:.0f}s  {s['n_words']} mots  {len(s['text'])} car")
