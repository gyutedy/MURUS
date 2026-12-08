#!/usr/bin/env python3
"""normalize_timestamped.py — NORMALISEUR UNIVERSEL de transcript -> transcript.json.

POURQUOI CE FICHIER
    En amont de `murus-clip-cerveau-gemini`, le transcript DOIT contenir des
    timestamps MOT-PAR-MOT (`words[]` : {word,start,end}). Sinon le cerveau
    bloque en `MISSING_WORD_TIMESTAMPS` et le BRAS ARME ne peut rien graver.

    Or l'operateur colle/upload souvent des transcripts qui n'ont PAS le mot
    par mot :
      - lignes `[00:00:03] texte`                (site de transcript gratuit)
      - SRT standard `00:00:03,000 --> 00:00:06,000`
      - WebVTT `00:00:03.000 --> 00:00:06.000`
      - JSON `{segments:[{start,end,text}]}`      (AssemblyAI, Gemini, etc.)
      - JSON `{words:[...]}`                        (deja word-level -> passe-plat)
      - texte brut sans aucun timestamp

    Ce module DETECTE le format et RECONSTRUIT des timestamps mot-par-mot en
    repartissant chaque segment/ligne dans son creneau de parole.

CONTRAT DE SORTIE (dev11.caption.transcript.v1 + extensions)
    {
      schema_version, video, vod_id, language, duration_s, total_words,
      words:   [{word,start,end}],         # TOUJOURS non vide si possible
      segments:[{start,end,text,words}],
      cues:    [{start,end,text}],
      srt:     "...",
      source:  "whisper" | "json_words" | "json_segments" | "srt" | "vtt"
               | "timestamped_lines" | "plain_text",
      word_level_timestamps_available: bool  # True=reels, False=reconstruits
    }
"""
from __future__ import annotations

import json
import re

SCHEMA = "dev11.caption.transcript.v1"
MAX_CUE_WORDS = 2
DEFAULT_LAST_LINE_SEC = 2.0
# duree moyenne par caractere parle (~15-18 car/s). Sert a NE PAS etirer
# les mots sur un long silence/musique entre deux segments.
CHAR_SECONDS = 0.055
MIN_WORD_SEC = 0.12
# pour le texte brut sans timestamps : on suppose ~2.6 mots/s (debit normal)
PLAIN_WORDS_PER_SEC = 2.6

# [00:00:03] ou [01:23:45] au debut de ligne
LINE_RE = re.compile(r"^\s*\[(\d{1,2}):(\d{2}):(\d{2})\]\s*(.*)$")
# tags a retirer : [music], [applause], [laughter], etc.
TAG_RE = re.compile(r"\[[^\]]*\]")
# SRT/VTT : "00:00:03,000 --> 00:00:06,000" ou "00:00:03.000 --> 00:00:06.000"
ARROW_RE = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)


def _ts_to_sec(h, m, s, ms=0) -> float:
    ms = str(ms).ljust(3, "0")[:3] if ms != 0 else "0"
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def _split_words(body: str):
    return [w for w in re.split(r"\s+", body.strip()) if w]


def _clean(body: str) -> str:
    body = TAG_RE.sub(" ", body or "")
    return re.sub(r"\s+", " ", body).strip()


def _srt_ts(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# ---------------------------------------------------------------------------
# ETAPE 1 — detection + lecture de TOUS les formats -> segments normalises
# ---------------------------------------------------------------------------
# Un "segment" interne = {"start": float, "end": float|None, "text": str}
# end=None signifie "inconnu" : on l'inferera du segment suivant.

def _parse_json(text: str):
    """Rend (segments, kind) ou None si ce n'est pas exploitable.

    kind = "json_words" (deja word-level) ou "json_segments" (a reconstruire).
    """
    try:
        obj = json.loads(text)
    except Exception:
        return None
    if isinstance(obj, list):
        obj = {"segments": obj}
    if not isinstance(obj, dict):
        return None

    # a) JSON deja word-level -> passe-plat (on garde les vrais timestamps)
    words_in = obj.get("words")
    if isinstance(words_in, list) and words_in:
        clean = []
        for w in words_in:
            if not isinstance(w, dict):
                continue
            tok = w.get("word") or w.get("text") or w.get("w")
            if tok is None or w.get("start") is None or w.get("end") is None:
                continue
            clean.append({"word": str(tok), "start": float(w["start"]), "end": float(w["end"])})
        if clean:
            return ("json_words", clean)

    # b) JSON segments (start/end/text) -> a reconstruire
    segs_in = obj.get("segments") or obj.get("utterances") or obj.get("chunks")
    if isinstance(segs_in, list) and segs_in:
        segs = []
        for s in segs_in:
            if not isinstance(s, dict):
                continue
            start = s.get("start", s.get("start_s"))
            end = s.get("end", s.get("end_s"))
            txt = s.get("text") or s.get("content") or ""
            if start is None:
                continue
            segs.append({"start": float(start),
                         "end": float(end) if end is not None else None,
                         "text": _clean(txt)})
        segs = [s for s in segs if s["text"]]
        if segs:
            return ("json_segments", segs)
    return None


def _parse_srt_vtt(text: str):
    """SRT / WebVTT -> liste de segments (start,end,text)."""
    segs = []
    lines = text.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        m = ARROW_RE.search(lines[i])
        if not m:
            i += 1
            continue
        start = _ts_to_sec(m.group(1), m.group(2), m.group(3), m.group(4))
        end = _ts_to_sec(m.group(5), m.group(6), m.group(7), m.group(8))
        i += 1
        body = []
        while i < n and lines[i].strip() and not ARROW_RE.search(lines[i]) and not lines[i].strip().isdigit():
            body.append(lines[i].strip())
            i += 1
        txt = _clean(" ".join(body))
        if txt:
            segs.append({"start": start, "end": end, "text": txt})
    return segs


def _parse_bracket_lines(text: str):
    """`[HH:MM:SS] texte` -> segments (end=None, infere du suivant)."""
    segs = []
    for raw in (text or "").splitlines():
        m = LINE_RE.match(raw)
        if not m:
            continue
        start = _ts_to_sec(m.group(1), m.group(2), m.group(3))
        body = _clean(m.group(4))
        if body:
            segs.append({"start": float(start), "end": None, "text": body})
    return segs


def _parse_plain(text: str):
    """Texte brut sans timestamp -> un seul flux, timings estimes."""
    body = _clean(text)
    if not body:
        return []
    return [{"start": 0.0, "end": None, "text": body}]


def detect_segments(text: str):
    """Rend (kind, segments). kind decrit la provenance."""
    s = (text or "").strip()
    if not s:
        return ("plain_text", [])
    # JSON ?
    if s[:1] in "[{":
        r = _parse_json(s)
        if r:
            return r
    # SRT / VTT ?
    if "-->" in s:
        segs = _parse_srt_vtt(s)
        if segs:
            return ("srt", segs)  # vtt traite pareil
    # [HH:MM:SS] ?
    segs = _parse_bracket_lines(s)
    if segs:
        return ("timestamped_lines", segs)
    # texte brut
    return ("plain_text", _parse_plain(s))


# ---------------------------------------------------------------------------
# ETAPE 2 — reconstruction mot-par-mot
# ---------------------------------------------------------------------------

def build_words(segments):
    """Repartit chaque segment dans son creneau de PAROLE (word-level estime).

    Piege : entre deux segments il peut y avoir un long silence ou de la
    musique (ex. 24 s puis 39 s). Etirer les mots sur tout le trou donnerait
    des mots de 5 s. On estime donc la duree reelle de parole (~par nombre de
    caracteres) et on utilise le plus court des deux : la parole reste groupee
    au debut du segment, le silence suit.
    """
    words = []
    n = len(segments)
    for i, seg in enumerate(segments):
        start = seg["start"]
        if seg.get("end") is not None:
            gap_end = seg["end"]
        elif i + 1 < n:
            gap_end = segments[i + 1]["start"]
        else:
            gap_end = start + DEFAULT_LAST_LINE_SEC
        if gap_end <= start:
            gap_end = start + 0.2
        toks = _split_words(seg["text"])
        if not toks:
            continue
        weights = [max(1, len(re.sub(r"[^\w]", "", t))) for t in toks]
        total = sum(weights) or len(toks)
        natural = max(total * CHAR_SECONDS, len(toks) * MIN_WORD_SEC)
        used = min(natural, gap_end - start)
        cursor = start
        for tok, wgt in zip(toks, weights):
            dur = used * (wgt / total)
            words.append({"word": tok, "start": round(cursor, 3), "end": round(cursor + dur, 3)})
            cursor += dur
    # passe de monotonie : deux segments peuvent partager le meme timestamp.
    for i in range(1, len(words)):
        if words[i]["start"] < words[i - 1]["end"] - 0.0005:
            shift = words[i - 1]["end"] - words[i]["start"]
            words[i]["start"] = round(words[i]["start"] + shift, 3)
            words[i]["end"] = round(words[i]["end"] + shift, 3)
    return words


def _plain_words(text: str):
    """Texte brut : timings estimes a debit constant (word-level approxime)."""
    toks = _split_words(_clean(text))
    words = []
    cursor = 0.0
    for tok in toks:
        dur = max(MIN_WORD_SEC, len(tok) * CHAR_SECONDS)
        words.append({"word": tok, "start": round(cursor, 3), "end": round(cursor + dur, 3)})
        cursor += dur
    return words


# ---------------------------------------------------------------------------
# ETAPE 3 — cues / segments / srt (contrat aval)
# ---------------------------------------------------------------------------

def build_cues(words):
    cues = []
    n = len(words)
    i = 0
    while i < n:
        group = words[i:i + MAX_CUE_WORDS]
        start = group[0]["start"]
        end = group[-1]["end"]
        if i + len(group) < n:
            end = max(end, words[i + len(group)]["start"])
        if end <= start:
            end = start + 0.2
        cues.append({"start": round(start, 3), "end": round(end, 3),
                     "text": " ".join(w["word"] for w in group)})
        i += len(group)
    return cues


def build_srt(cues):
    out = []
    for idx, cue in enumerate(cues, 1):
        out += [str(idx), f"{_srt_ts(cue['start'])} --> {_srt_ts(cue['end'])}", cue["text"], ""]
    return "\n".join(out)


def build_segments(words, max_words=12):
    segs = []
    for i in range(0, len(words), max_words):
        g = words[i:i + max_words]
        if not g:
            continue
        segs.append({"start": g[0]["start"], "end": g[-1]["end"],
                     "text": " ".join(w["word"] for w in g), "words": g})
    return segs


# ---------------------------------------------------------------------------
# POINT D'ENTREE
# ---------------------------------------------------------------------------

def normalize(text, vod_url="", vod_id="", language="en"):
    """Normalise n'importe quel transcript en contrat word-level.

    Garantit `words[]` non vide des qu'il y a du texte. Leve ValueError si
    le texte est vraiment vide.
    """
    kind, segments = detect_segments(text)

    if kind == "json_words":
        words = segments            # deja des mots {word,start,end}
        available = True
    elif kind == "plain_text":
        words = _plain_words(text)
        available = False
    else:
        words = build_words(segments)
        available = False

    if not words:
        raise ValueError(
            "transcript vide ou illisible (aucun mot exploitable). "
            "Formats acceptes : [HH:MM:SS] texte, SRT, VTT, JSON "
            "{segments|words}, ou texte brut."
        )

    cues = build_cues(words)
    duration = words[-1]["end"] if words else 0.0
    return {
        "schema_version": SCHEMA,
        "video": vod_url,
        "vod_id": vod_id,
        "language": language,
        "duration_s": round(duration, 3),
        "total_words": len(words),
        "words": words,
        "segments": build_segments(words),
        "cues": cues,
        "srt": build_srt(cues),
        "source": kind,
        "word_level_timestamps_available": available,
    }


if __name__ == "__main__":
    import sys
    txt = sys.stdin.read()
    print(json.dumps(normalize(txt), ensure_ascii=False, indent=2))
