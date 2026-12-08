# MURUS · Journal de Campagne

Historique des frégates, des déploiements et des jalons de la flotte.

---

## Légende

- **Frégate** : skill autonome (IN/ → OUT/) isolée dans son dossier.
- **Gardien** : `MRM_CUSTOS.py`, valide les transferts.
- **Contrat** : le fichier `OUT/` d'une frégate, schéma stable.

---

## Journal

### 2026-12-07 — Fondation de la flotte MURUS

- Création du vaisseau `MURUS` (dépôt public).
- **F01_FORRIX** : transcription word-level rapatriée depuis l'ancien projet
  `murus-clip-transcription`. Statut : ACTIVE, déployée sur Modal.
  - 4 entrées : Twitch/Kick (url), fichier <20 Mo, transcript YouTube collé,
    transcript `.txt/.srt/.vtt`.
  - Contrat `dev11.caption.transcript.v1` (words / segments / cues / srt).
  - Bot Telegram `@Kurogezadjz_bot` + watchdog Cloudflare 24/7.
  - Budget : `/budget`, `/seuil N` (prévention 80/95 %, défaut 1 $).
- **F02_...** : placeholder en attente du second skill.

### 2026-12-08 — Passage du bot en WEBHOOK (fin du drip de credit)

**Probleme** : le bot tournait en *polling* (interrogeait Telegram en boucle),
gardant un conteneur Modal allume 24h/24 meme inactif => ~5 $/mois de "drip".

**Solution** : bot webhook. Telegram appelle un endpoint Modal uniquement
quand il y a un message. Inactif = 0 conteneur = 0 cout.

- Nouveau `modal_bot_web.py` : endpoint ASGI `/tg`, spawn `process_update`.
- `bot_state.py` : persistance de l'etat (langue/moteur/vod/pending) via Dict,
  car le webhook est sans etat entre messages.
- Train de jobs synchrone (`MURUS_SYNC=1`) : plus de threads tues en fin de requete.
- `deploy_all.py` : deploie le bot web + `register_webhook` (pose le webhook seul).
- Ancien bot polling + watchdog arretes. Watchdog Cloudflare plus necessaire.

**Verifie en reel** : reponse en ~1 s, toutes les apps a 0 tache au repos.
Commit `cb111a0`.

### 2026-12-08 — F01 : normaliseur universel (fix MISSING_WORD_TIMESTAMPS)

**Probleme** : `murus-clip-cerveau-gemini` bloquait en `MISSING_WORD_TIMESTAMPS`
car le transcript d'entree n'avait pas de word-level (`words[]` vide). Le
normaliseur F01 ne comprenait QU'UN format (`[HH:MM:SS] texte`) ; SRT/VTT,
JSON {segments|words} et texte brut echouaient, et un `.json` uploade partait
a tort vers whisper (traite comme audio).

**Fix `normalize_timestamped.py` — detection automatique de format** :
  - `[HH:MM:SS] texte` (timestamped_lines)
  - SRT / WebVTT (`00:00:03,000 --> ...`, `.` ou `,`)
  - JSON `{words:[...]}`   -> passe-plat (vrais timestamps, available=True)
  - JSON `{segments|utterances|chunks:[...]}` -> reconstruction
  - texte brut sans timestamp -> timings estimes a debit constant
  Garantit `words[]` non vide ; leve ValueError ; si vide -> erreur explicite.
  Ajoute `source` et `word_level_timestamps_available` (True=reels, False=reconstruits).

**Fix routage** :
  - `_looks_like_transcript` reconnait SRT/VTT/JSON (et exclut les packs clips).
  - `f02_bridge` ne prend un `.json` que si c'est un pack de decoupe (cle `clips`).
  - upload `.json` -> normalisation (plus whisper).
  - `format_transcript` (whisper) marque `word_level_timestamps_available: True`.

**Teste** : 7 formats -> words non vide ; routage JSON transcript->F01,
pack clips->F02, SRT->F01. Deploye sur `murus-bot-web`.
