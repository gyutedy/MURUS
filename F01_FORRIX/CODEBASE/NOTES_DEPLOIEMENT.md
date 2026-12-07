# Notes de deploiement (2026-12-05, MAJ mode parallele)

## Service Modal

App `murus-transcribe` (profil `natsudra479`, actif)
Endpoint : https://natsudra479--murus-transcribe-api.us-east.modal.run
Mode : CPU, whisper `small` (T4 exige un moyen de paiement)

## Deux modes

| Mode | Comment | Quand |
|---|---|---|
| Mono | `chunks:1` | audio < 90 s, ou GPU |
| Parallele | `chunks:N` (2..16) | audio long en CPU |

Le parallele : yt-dlp telecharge UNE fois, ffmpeg decoupe en N morceaux,
chaque morceau transcrit dans un conteneur separe (starmap), offsets reajoutes,
fusion. Verifie : 58 s en 4 morceaux -> HTTP 200, 81 mots, span 1.1->53.2,
aucun trou.

## Debit mesure (CPU, small)

- ratio CPU/audio ≈ 0,47 (reperes reels, pas estimes)
- 1 h audio ≈ 28 min mono
- 3 h audio ≈ 85 min mono, ou ≈ 11 min en 8 morceaux

## Limites

- T4 verrouille tant qu'aucune carte n'est enregistree (politique Modal).
- YouTube : bot-check. Prevu pour Twitch.
- L'endpoint doit appeler `transcribe_url.remote.aio` (pas `.local`) sinon le
  starmap casse dans le contexte async.
