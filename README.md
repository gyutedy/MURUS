# MURUS
## Pipeline de transcription & sous-titrage word-level — piloté depuis Telegram, 100 % cloud

> *« Iron Within. Iron Without. »* — Iron Warriors

---

## VICTORIA AETERNA

**Flotte MURUS — en construction**
La forteresse tient. Les frégates s'assemblent. Que l'Omnissiah guide chaque octet.

```
[██████░░░░░░░░░░] F01_FORRIX — transcription ........ ACTIVE (déployée)
[████████████████] F02_KROEGER — découpe de clips .... ACTIVE (code prêt)
```

---

## Présentation

**MURUS** (latin *murus* : muraille, rempart) est une flotte de skills autonomes,
chacune isolée dans sa **frégate**. Chaque frégate a un `IN/` (matière première),
un `OUT/` (livrable-contrat) et un `CODEBASE/` (le code). Tout transit inter-frégate
passe par le gardien `MRM_CUSTOS.py`.

Axiome de base : **le PC est une télécommande**. Tout tourne dans le cloud
(Modal). Le bot est en *webhook* : rien ne tourne quand il n'y a pas de message.

---

## Les frégates

| Frégate | Nom | Rôle | Statut |
|---------|-----|------|--------|
| F01 | FORRIX | Transcription word-level (YouTube/Twitch/Kick/fichier/transcript) → `transcript.json` | ✅ active |
| F02 | KROEGER | Découpe de clips depuis une VOD → clips .mp4 + liens (GitHub/Modal) | ✅ active |

La nomenclature vient du lore Warhammer 40K — Légion des Iron Warriors (Olympia,
maîtres du siège et de la fortification).

---

## F01_FORRIX — la transcription

FORRIX capte la parole au mot près et produit un contrat `transcript.json` prêt
pour le sous-titrage mot par mot. Pilotée depuis **Telegram** (`@Kurogezadjz_bot`).

### Les 4 entrées

| Entrée | Comment |
|--------|---------|
| Twitch / Kick | coller le lien |
| Fichier audio/vidéo | pièce jointe (< 20 Mo) |
| Transcript YouTube | coller le texte `[HH:MM:SS]` ou envoyer `.txt/.srt/.vtt` |
| *(YouTube par lien direct)* | ❌ bloqué (IP datacenter) — contourné par le transcript collé |

### Commande de résultat

```json
{
  "schema_version": "dev11.caption.transcript.v1",
  "words":    [{"word": "incredible", "start": 3.00, "end": 3.90}],
  "segments": [{ "start": 3.0, "end": 4.4, "text": "incredible steam." }],
  "cues":     [{"start": 3.0, "end": 4.4, "text": "incredible steam."}],
  "srt":      "1\n00:00:03,000 --> 00:00:04,400\nincredible steam.\n"
}
```

---

## F02_KROEGER — la découpe de clips

KROEGER consomme le JSON de découpe (`murus-v2-gemini`) + un lien VOD, découpe
chaque clip (bornes `segment.in`/`segment.out`) et l'envoie sur Telegram
(**fichier** `.mp4` **+ lien direct** catbox).

Deux moteurs, **choisis à chaque job** :

| Moteur | Déclenchement | Coût |
|--------|---------------|------|
| GitHub Actions | workflow matrix (1 job/clip) | gratuit (repo public) |
| Modal | starmap (1 conteneur/clip) | ~0,0004 $/clip |

Si GitHub échoue, le bot **demande** la permission de basculer sur Modal.
Rotation de token + alertes budget : Modal uniquement (comme F01).

---

## Architecture de la flotte

```
MURUS/
├── README.md                  ← ce fichier
├── MRM_CUSTOS.py              ← gardien inter-frégate (valide IN/OUT)
├── MRM_CODEDUMP.py            ← snapshot du codebase
├── TRACKING/
│   ├── MURUS_CAMPAIGN_LOG.md
│   └── MURUS_TRANSFER_LOG.md
├── SHARED/{IN,OUT}/
├── METAPROMPTS/
├── F01_FORRIX/
│   ├── IN/                    ← VOD, fichiers, transcripts collés
│   ├── OUT/                   ← transcript.json
│   └── CODEBASE/              ← le code + README_DEV.md
└── F02_KROEGER/               ← découpe de clips (GitHub/Modal)
    ├── IN/
    ├── OUT/
    └── CODEBASE/
```

---

## Axiomes du projet

1. **Cloud-first** — Telegram → Modal → transcript. Le PC peut être éteint.
2. **Isolation des frégates** — chaque frégate ne connaît que son `IN/` et son `OUT/`.
3. **Transfert validé** — tout transit inter-frégate passe par `MRM_CUSTOS.py`.
4. **Secret jamais dans le code** — tokens dans `~/.modal.toml` ou secrets Modal nommés.
5. **24/7 sans coût fixe** — le bot est en *webhook* : Telegram appelle Modal
   seulement quand il y a un message. Inactif = 0 conteneur = 0 coût. Plus de
   watchdog à maintenir.
6. **Contrat de données stable** — `dev11.caption.transcript.v1`, mot-par-mot obligatoire.

---

## Gardien de flotte

```bash
python MRM_CUSTOS.py --frigate F01 --mode check-in
```

---

*Nomenclature tirée du lore Warhammer 40K — Iron Warriors.*
