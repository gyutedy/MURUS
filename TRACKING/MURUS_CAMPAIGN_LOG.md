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
