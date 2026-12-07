#!/usr/bin/env python3
"""normalize_timestamped.py — transcript `[HH:MM:SS] texte` -> transcript.json.

POURQUOI CE FICHIER
    YouTube bloque les IP datacenter (Modal). Contournement : l'operateur
    recupere le transcript sur un site gratuit, au format

        [00:00:03] incredible steam. How many people here
        [00:00:06] do not make social media content because

    Un timestamp par LIGNE (pas par mot). Or le sous-titrage a besoin du
    mot par mot. Ce module reconstruit des timestamps mot par mot en
    repartissant chaque ligne dans son creneau [t_i, t_{i+1}].

    Les lignes sont souvent coupees en plein milieu d'une phrase : on s'en
    fiche, car on reconstruit un FLUX DE MOTS continu. Les cues sont
    redecoupees apres, independamment des frontieres de ligne.

SORTIE
    Meme contrat que le reste du projet : {words, segments, cues, srt},
    pret pour format_transcript. Compatible `dev11.caption.transcript.v1`.
"""
from __future__ import annotations

import re

SCHEMA = "dev11.caption.transcript.v1"
MAX_CUE_WORDS = 2
DEFAULT_LAST_LINE_SEC = 2.0
# duree moyenne par caractere parle (~15-18 car/s). Sert a NE PAS etirer
# les mots sur un long silence/musique entre deux lignes.
CHAR_SECONDS = 0.055
MIN_WORD_SEC = 0.12

# [00:00:03] ou [01:23:45] au debut de ligne
LINE_RE = re.compile(r"^\s*\[(\d{1,2}):(\d{2}):(\d{2})\]\s*(.*)$")
# tags a retirer : [music], [applause], [laughter], etc.
TAG_RE = re.compile(r"\[[^\]]*\]")


def _ts_to_sec(h: str, m: str, s: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s)


def parse_lines(text: str):
    """-> liste de (start_sec, texte_nettoye). Ignore les lignes sans timestamp."""
    out = []
    for raw in (text or "").splitlines():
        m = LINE_RE.match(raw)
        if not m:
            continue
        start = _ts_to_sec(m.group(1), m.group(2), m.group(3))
        body = TAG_RE.sub(" ", m.group(4))
        body = re.sub(r"\s+", " ", body).strip()
        if body:
            out.append((float(start), body))
    return out


def _split_words(body: str):
    return [w for w in re.split(r"\s+", body.strip()) if w]


def _srt_ts(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_words(parsed):
    """Repartit chaque ligne dans son creneau de PAROLE.

    Piege : entre deux lignes il peut y avoir un long silence ou de la
    musique (ex. [00:00:24] puis [00:00:39]). Etirer les mots sur tout le
    trou donnerait des mots de 5 s. On estime donc la duree reelle de
    parole (~par nombre de caracteres) et on utilise le plus court des
    deux : la parole reste groupee au debut de la ligne, le silence suit.
    """
    words = []
    n = len(parsed)
    for i, (start, body) in enumerate(parsed):
        if i + 1 < n:
            gap_end = parsed[i + 1][0]
        else:
            gap_end = start + DEFAULT_LAST_LINE_SEC
        if gap_end <= start:
            gap_end = start + 0.2
        toks = _split_words(body)
        if not toks:
            continue
        weights = [max(1, len(re.sub(r"[^\w]", "", t))) for t in toks]
        total = sum(weights) or len(toks)
        # duree naturelle estimee, bornee par le trou disponible
        natural = max(total * CHAR_SECONDS, len(toks) * MIN_WORD_SEC)
        used = min(natural, gap_end - start)
        cursor = start
        for tok, wgt in zip(toks, weights):
            dur = used * (wgt / total)
            words.append({"word": tok, "start": round(cursor, 3), "end": round(cursor + dur, 3)})
            cursor += dur
    # passe de monotonie : deux lignes peuvent partager le meme timestamp
    # (ex. "[00:03:47] >> Okay," suivi de "[00:03:47] >> you know...").
    # On pousse chaque mot apres la fin du precedent pour eviter tout retour.
    for i in range(1, len(words)):
        if words[i]["start"] < words[i - 1]["end"] - 0.0005:
            shift = words[i - 1]["end"] - words[i]["start"]
            words[i]["start"] = round(words[i]["start"] + shift, 3)
            words[i]["end"] = round(words[i]["end"] + shift, 3)
    return words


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


def normalize(text, vod_url="", vod_id="", language="en"):
    parsed = parse_lines(text)
    if not parsed:
        raise ValueError("aucune ligne au format [HH:MM:SS] texte trouvee")
    words = build_words(parsed)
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
        "source": "timestamped_lines",
    }


if __name__ == "__main__":
    import json
    import sys
    txt = sys.stdin.read()
    print(json.dumps(normalize(txt), ensure_ascii=False, indent=2))
