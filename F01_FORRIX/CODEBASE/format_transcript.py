#!/usr/bin/env python3
"""format_transcript.py — normalise une sortie whisper en transcript pret a
graver en sous-titres mot par mot.

POURQUOI CE FICHIER
    whisper rend des mots avec un espace de tete (" Hello?"), des doublons
    colles ("the the"), des durees nulles ou inversees. Un sous-titrage mot
    par mot ne pardonne rien : chaque cue a besoin d'un debut < fin, d'un mot
    nettoye et d'une duree affichable. Cette fonction fait ce nettoyage et
    produit un contrat stable.

CONTRAT DE SORTIE  (dev11.caption.transcript.v1 + extras sous-titrage)
    {
      "schema_version": "dev11.caption.transcript.v1",
      "video": "<vod_url>",
      "vod_id": "<id>",
      "language": "en",
      "duration_s": <float|null>,
      "total_words": <int>,
      "words":   [{"word","start","end"}],          # mot par mot, propre
      "segments":[{"start","end","text","words"}],  # phrases (whisper segs)
      "cues":    [{"start","end","text"}],          # 1-2 mots, prets a graver
      "srt": "<contenu .srt>"                        # cue par cue
    }

REGLES
    - un mot sans start<end est jete (jamais de duree inventee).
    - espaces de tete/queue retires ; le mot garde sa ponctuation.
    - doublon colle (meme mot, debut <= fin precedente + 0.05) fusionne.
    - cue = 1 ou 2 mots (style TikTok), jamais plus.
"""
from __future__ import annotations

SCHEMA = "dev11.caption.transcript.v1"
MAX_CUE_WORDS = 2


def _srt_ts(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def clean_words(raw_words):
    """-> liste [{word,start,end}] nettoyee, ordonnee, sans duree nulle.

    Fusionne aussi les fragments que faster-whisper separe : contractions
    (y + 'all -> y'all), mots composes (Part + -time), abreviations
    (p + .m), etc. Un fragment qui commence par ' - . , ; : ou qui n'est que
    ponctuation est colle au mot precedent (sans espace), en etendant son end.
    """
    out = []
    for item in raw_words or []:
        if not isinstance(item, dict):
            continue
        word = str(item.get("word") or "").strip()
        try:
            start = float(item.get("start"))
            end = float(item.get("end"))
        except (TypeError, ValueError):
            continue
        if not word or end <= start:
            continue
        # fusion des fragments (faster-whisper coupe contractions/mots composes)
        if out and _is_fragment(word):
            prev = out[-1]
            prev["word"] = prev["word"] + word   # sans espace : 'all, -time, .m
            prev["end"] = round(max(prev["end"], end), 3)
            continue
        key = word.rstrip(".,!?;:").lower()
        if out:
            prev = out[-1]
            prev_key = prev["word"].rstrip(".,!?;:").lower()
            if key == prev_key and start <= prev["end"] + 0.05:
                prev["end"] = max(prev["end"], end)
                continue
        out.append({"word": word, "start": round(start, 3), "end": round(end, 3)})
    out.sort(key=lambda w: (w["start"], w["end"]))
    return out


# un fragment a recoller au mot precedent : commence par ponctuation collante,
# ou n'est fait que de ponctuation
_FRAGMENT_START = ("'", "\u2019", "-", ".", ",", ";", ":", "!")


def _is_fragment(word: str) -> bool:
    if not word:
        return False
    if word[0] in _FRAGMENT_START:
        return True
    # token purement ponctuel (aucune lettre/chiffre)
    if not any(c.isalnum() for c in word):
        return True
    return False


def build_cues(words):
    """Groupe les mots par paquets de 1-2, chaque cue allant du debut du 1er
    mot a la fin du dernier (ou au debut du cue suivant, selon ce qui coupe)."""
    cues = []
    n = len(words)
    i = 0
    while i < n:
        group = words[i:i + MAX_CUE_WORDS]
        start = group[0]["start"]
        end = group[-1]["end"]
        # si un mot suit, le cue meurt au debut du suivant : affichage continu
        if i + len(group) < n:
            end = max(end, words[i + len(group)]["start"])
        if end <= start:
            end = start + 0.2
        cues.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "text": " ".join(w["word"] for w in group),
        })
        i += len(group)
    return cues


def build_srt(cues) -> str:
    lines = []
    for idx, cue in enumerate(cues, 1):
        lines.append(str(idx))
        lines.append(f"{_srt_ts(cue['start'])} --> {_srt_ts(cue['end'])}")
        lines.append(cue["text"])
        lines.append("")
    return "\n".join(lines)


def build_segments(raw_segments, words):
    """Phrases whisper si fournies ; sinon on reconstitue par paquets de 12 mots."""
    segs = []
    for seg in raw_segments or []:
        if not isinstance(seg, dict):
            continue
        text = str(seg.get("text") or "").strip()
        try:
            start = float(seg.get("start"))
            end = float(seg.get("end"))
        except (TypeError, ValueError):
            continue
        if not text or end <= start:
            continue
        segs.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "text": text,
            "words": [w for w in words if w["start"] >= start - 0.01 and w["end"] <= end + 0.01],
        })
    if segs:
        return segs
    # fallback : groupes de 12 mots
    for i in range(0, len(words), 12):
        group = words[i:i + 12]
        if not group:
            continue
        segs.append({
            "start": group[0]["start"],
            "end": group[-1]["end"],
            "text": " ".join(w["word"] for w in group),
            "words": group,
        })
    return segs


def format_transcript(raw, vod_url="", vod_id="", language="en", duration_s=None):
    """Point d'entree : dict whisper brut -> contrat pret a graver."""
    raw = raw if isinstance(raw, dict) else {}
    words = clean_words(raw.get("words"))
    segments = build_segments(raw.get("segments"), words)
    cues = build_cues(words)
    return {
        "schema_version": SCHEMA,
        "video": vod_url or str(raw.get("video") or ""),
        "vod_id": vod_id or str(raw.get("vod_id") or ""),
        "language": language or str(raw.get("language") or "en"),
        "duration_s": duration_s if duration_s is not None else raw.get("duration_s"),
        "total_words": len(words),
        "words": words,
        "segments": segments,
        "cues": cues,
        "srt": build_srt(cues),
        # whisper fournit de vrais timestamps mot-par-mot
        "word_level_timestamps_available": True,
    }


if __name__ == "__main__":
    import json
    import sys
    raw = json.load(sys.stdin)
    print(json.dumps(format_transcript(raw), ensure_ascii=False, indent=2))
