# Contrat `transcript.json` — transcript word-level pour sous-titrage

Schéma : `dev11.caption.transcript.v1` (compatible avec le moteur de gravure LACRIMAE).
`null` et chaînes vides interdits pour les champs livrables. Temps en secondes flottantes.

```json
{
  "schema_version": "dev11.caption.transcript.v1",
  "video": "https://twitch.tv/videos/2927914500",
  "vod_id": "2927914500",
  "language": "en",
  "duration_s": 10570.3,
  "total_words": 5313,
  "words": [
    {"word": "Hello?", "start": 200.05, "end": 200.77},
    {"word": "You", "start": 201.13, "end": 201.21}
  ],
  "segments": [
    {"start": 200.05, "end": 205.9, "text": "Hello? You can ...", "words": [ ... ]}
  ],
  "cues": [
    {"start": 200.05, "end": 201.21, "text": "Hello? You"},
    {"start": 201.21, "end": 201.50, "text": "can the"}
  ],
  "srt": "1\n00:03:20,050 --> 00:03:21,210\nHello? You\n\n..."
}
```

## Règles de nettoyage (appliquées par `format_transcript.py`)

| Cas | Traitement |
|---|---|
| Espace de tête `" Hello"` | retiré → `"Hello"` |
| `end <= start` (durée nulle/inversée) | mot **jeté** (jamais inventé) |
| Doublon collé même mot, début ≤ fin précédente + 0.05 s | fusionné (fin = max) |
| Mot vide / non numérique | jeté |
| Ordre | trié par `start` |

## Ce que lit le sous-titrage mot par mot

- **`cues[]`** est l'unité de gravure : chaque cue = 1–2 mots, affiché de `start` à `end`.
- Quand un cue en suit un autre, sa fin est poussée au début du suivant → affichage sans trou.
- **`srt`** = le même découpage, prêt pour `ffmpeg -vf subtitles=` ou tout lecteur.
- **`words[]`** = la matière brute, pour re-découper autrement (style karaoké, highlight).

## Mapping vers `murus-clip-cerveau`

Le contrat `selection.json` attend `transcript.words[]` de forme `{w, s, e}`. Conversion directe :

| transcript.json | selection.json |
|---|---|
| `word` | `w` |
| `start` | `s` |
| `end` | `e` |

## Garde-fous

- `total_words > 0` obligatoire, sinon la transcription est un échec.
- Aucun cue plus court que 0.2 s (plancher d'affichage).
- Le français (`fr`) est une option de contrôle ; la livraison lit la langue source.
