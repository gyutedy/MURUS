# F01 FORRIX — README DEV
## Transcription word-level → transcript.json

---

## Rôle

FORRIX prend une **source vidéo/audio** (lien Twitch/Kick, fichier, ou transcript
collé) et produit un **`transcript.json` mot-par-mot** (`dev11.caption.transcript.v1`).
C'est le carburant du sous-titrage. Piloté depuis Telegram, exécuté dans Modal.

---

## Stack

| Outil | Version | Rôle |
|-------|---------|------|
| Python | 3.12 | Runtime |
| faster-whisper | 1.1.1 | Transcription (modèle `small`, CPU) |
| yt-dlp | latest | Téléchargement Twitch/Kick |
| ffmpeg | système | Normalisation + découpage en chunks |
| Modal | — | Exécution cloud (API + bot + watchdog) |
| Cloudflare Workers | — | Cron de relance 24/7 |

---

## Inputs / Outputs

```
F01_FORRIX/
├── IN/                       ← sources
│   ├── (URL Twitch/Kick)     ← envoyée via Telegram
│   ├── (*.mp4 / *.mp3 ...)   ← fichier < 20 Mo
│   └── (*.txt/*.srt/*.vtt)   ← transcript YouTube collé/uploadé
├── OUT/
│   └── transcript.json       ← contrat dev11.caption.transcript.v1
└── CODEBASE/
    ├── modal_transcribe.py     ← SERVICE cœur (whisper, yt-dlp, chunks, coût)
    ├── telegram_transcribe.py  ← BOT (commandes, budget, routing)
    ├── normalize_timestamped.py← [HH:MM:SS] → transcript.json
    ├── format_transcript.py    ← words → segments → cues → srt
    ├── modal_bot.py            ← app Modal du bot
    ├── modal_watchdog.py       ← endpoint de relance
    ├── deploy_watchdog.py      ← déploie le watchdog + token
    ├── launch_bot.py           ← lance/relance le bot
    ├── rotate_token.py         ← rotation sûre des tokens
    ├── cloudflare/
    │   ├── watchdog.js         ← cron Cloudflare (5 min)
    │   └── wrangler.toml
    ├── CONTRAT_TRANSCRIPT.md   ← schéma détaillé
    └── NOTES_DEPLOIEMENT.md    ← procédure de déploiement
```

---

## Schéma transcript.json

```json
{
  "schema_version": "dev11.caption.transcript.v1",
  "video": "https://...",
  "vod_id": "2949431461",
  "language": "en",
  "duration_s": 362.12,
  "total_words": 1122,
  "words":    [{"word": "incredible", "start": 3.0, "end": 3.9}],
  "segments": [{"start": 3.0, "end": 4.4, "text": "incredible steam.", "words": [...]}],
  "cues":     [{"start": 3.0, "end": 4.4, "text": "incredible steam."}],
  "srt":      "1\n00:00:03,000 --> 00:00:04,400\nincredible steam.\n",
  "metrics":  {"wall_s": 12.0, "compute_s": 8.0, "containers": 2, "cost_estimate_usd": 0.0021}
}
```

`cues` = unité de gravure (1-2 mots). `srt` = prêt pour ffmpeg.

---

## Les 4 entrées & leur routage

| Entrée | Détection | Fonction |
|--------|-----------|----------|
| Twitch/Kick | URL | `transcribe_url` |
| Fichier audio/vidéo | pièce jointe < 20 Mo | `transcribe_upload` |
| Transcript YouTube | ≥3 lignes `[HH:MM:SS]` ou `.txt/.srt/.vtt` | `normalize_timestamped` (local, pas de whisper) |
| YouTube direct | ❌ | bloqué (IP datacenter) |

---

## Services Modal déployés

| App | Rôle |
|-----|------|
| `murus-transcribe` | API de transcription (whisper CPU) |
| `murus-bot` | bot Telegram (secret nommé `murus-telegram`) |
| `murus-watchdog` | relance auto du bot |

Dicts persistants : `murus-spend` (budget), `murus-bot-lock` (verrou anti-doublon).
Volume : `murus-transcripts`.

---

## Commandes Telegram

| Commande | Rôle |
|----------|------|
| `/transcris <url>` | lancer une transcription |
| `/langue en\|fr` | langue |
| `/chunks N` | découpe parallèle (2-16) |
| `/statut` | état de la dernière tâche |
| `/budget` | coût cumulé + seuil |
| `/seuil N` | alertes budget (défaut 1 $) |

---

## Déploiement (résumé)

```bash
# service de transcription
python -m modal deploy scripts/modal_transcribe.py

# bot
python -m modal deploy scripts/modal_bot.py
python scripts/launch_bot.py

# watchdog + Cloudflare
python scripts/deploy_watchdog.py
cd cloudflare && npx wrangler deploy
```

Voir `NOTES_DEPLOIEMENT.md` pour le détail.
