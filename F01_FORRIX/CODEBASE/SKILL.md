---
name: murus-clip-transcription
description: >-
  Transcrit une VOD en mots horodatés (word-level) sur Modal, piloté depuis
  Telegram, et produit un transcript prêt à graver en sous-titres mot par mot
  (words/segments/cues/srt). Utiliser pour obtenir un transcript exploitable
  par murus-clip-cerveau, pour le sous-titrage word-by-word, ou pour lancer une
  transcription sans PC. Ne sélectionne ni ne rend aucun clip.
---
# MURUS · TRANSCRIPTION

## Mission
Transformer une URL de VOD en transcript word-level propre, **entièrement dans le cloud** (Modal), piloté depuis **Telegram**. Sortie : `transcript.json` conforme à `dev11.caption.transcript.v1`, avec `words`, `segments`, `cues` et `srt` pour le sous-titrage mot par mot.

## Rien ne tourne en local
Le PC peut être éteint. Le bot Telegram vit dans une sandbox Modal ; la transcription tourne sur GPU Modal. Aucune session à surveiller, aucun watchdog.

```
Telegram  --polling-->  bot (sandbox Modal)  -->  transcribe_url (GPU Modal)
                              │                        │ yt-dlp + faster-whisper
                              ▼                        ▼
                        réponse + fichier        transcript.json (Volume)
```

## Porte d'entrée
Avant de lancer, vérifier :
- une URL `http(s)` de VOD Twitch/YouTube,
- la langue (`en` par défaut ; le sous-titrage suit la langue source),
- que `TELEGRAM_ALLOWED_USER_ID` est défini (sinon tout le monde passe).

En cas de doute, `/statut` avant d'envoyer une deuxième URL.

## Utilisation (côté opérateur)
1. `/langue en` (ou `fr`) pour fixer la langue du transcript.
2. `/transcris https://twitch.tv/videos/…` — ou colle simplement l'URL.
3. Le bot répond le résumé (langue, mots, durée), envoie `transcript.json`, puis un aperçu texte.
4. `/statut` pour l'état.

## Contrat de sortie
Voir `references/CONTRAT_TRANSCRIPT.md`. En bref :

- `words[]` : `{word, start, end}` — un mot, timestamps en secondes, `end > start`.
- `segments[]` : phrases whisper (`start, end, text, words`).
- `cues[]` : paquets de 1–2 mots (`start, end, text`) — **l'unité de gravure**.
- `srt` : le même découpage au format SubRip.
- Seuls comptent les mots ; aucun timestamp inventé, aucune durée nulle.

## Règles bloquantes
- Un mot sans `start < end` est jeté, jamais « réparé » à l'aveugle.
- Les doublons collés (« the the ») sont fusionnés.
- La langue du transcript = langue de la VOD ; le français n'est qu'une option de contrôle.
- Ne jamais déclarer une transcription livrée sans `total_words > 0`.
- Ne dépendre d'aucun serveur local : le PC ne fait qu'envoyer un message.

## Scripts
- `scripts/modal_transcribe.py` — service Modal (yt-dlp + faster-whisper + formatage), `modal deploy`.
- `scripts/telegram_transcribe.py` — pont Telegram long-polling (tourne dans la sandbox).
- `scripts/launch_bot.py` — lance le bot dans une sandbox Modal détachée.
- `scripts/format_transcript.py` — nettoyage + cues + srt (pur, testable).

## Aller plus loin
Le `selection.json` de `murus-clip-cerveau` attend `transcript.words[]` avec `w/s/e` : les `words[]` de ce transcript s'y mappent directement. Le `cues[]` alimente le sous-titrage mot par mot du bras armé.
