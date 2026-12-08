# F02 KROEGER — Contrat de données (FIGÉ)

Frégate de **découpe de clips** depuis une VOD. Consomme le JSON `murus-v2-gemini`
produit par le pipeline externe, découpe chaque clip et l'envoie sur Telegram.

---

## Entrée (IN) — ce que l'opérateur fournit

L'opérateur envoie au bot :

1. **Le moteur** : `github` ou `modal` (choix obligatoire à chaque job)
2. **Le lien VOD** complet (ex. `https://www.twitch.tv/videos/2949431461`)
3. **Le JSON de découpe** (`murus-v2-gemini`), fichier `.json` ou collé

Garde-fou : le `vod_id` du JSON doit correspondre au lien. Sinon → refus.

---

## Schéma du JSON d'entrée (extrait utile)

```json
{
  "schema_version": "murus-v2-gemini",
  "source": {
    "vod_id": "2949431461",
    "total_vod_duration_s": 5623.488
  },
  "clips": [
    {
      "clip_id": "CLIP_01",
      "rank": 1,
      "segment": { "in": 1503.82, "out": 1521.4, "duration_s": 17.58 },
      "metadata": { "title_en_us": "Permission to Chat Like That?" },
      "fr_control": { "title": "Permission de parler comme ça dans le chat ?" }
    }
  ]
}
```

### Champs lus par F02 (strictement)

| Champ | Usage |
|---|---|
| `source.vod_id` | garde-fou vs le lien VOD |
| `source.total_vod_duration_s` | vérifier que `out <= durée` |
| `clips[].clip_id` | nom du fichier (`CLIP_01.mp4`) |
| `clips[].rank` | ordre d'envoi |
| `clips[].segment.in` | **start de découpe (secondes, float)** |
| `clips[].segment.out` | **end de découpe (secondes, float)** |
| `clips[].metadata.title_en_us` | légende Telegram |
| `clips[].fr_control.title` | légende Telegram (FR) |

Les champs `score_breakdown`, `boundary_proof`, `proof`, `copy`, `gaps`, `missing`,
`transcript.words` sont **ignorés pour la découpe** (traçabilité seulement).

---

## Traitement (1 job = 1 clip)

Pour chaque clip, sur le moteur choisi :

```
yt-dlp --download-sections "*IN-OUT"       # télécharge SEULEMENT le segment
  → ffmpeg -t (OUT-IN) -c copy clip.mp4    # découpe exacte, pas de ré-encode
  → serveur Modal (upload)                 # lien direct
  → Telegram : fichier .mp4 + lien
```

- `-c copy` par défaut ; ré-encodage 720p seulement si trop lourd.
- Jamais de téléchargement de la VOD entière.

---

## Sortie (OUT) — par clip

- **fichier** `{clip_id}.mp4` sur Telegram
- **+** un **lien direct** (serveur Modal `.../dl/CLIP_01.mp4`)
- légende : `{clip_id} · rank {rank}` + `title_en_us` + `title` (FR)

Si un clip dépasse 50 Mo → Telegram refuse le fichier, **le lien reste valable**.

---

## Les deux moteurs

| | GitHub Actions | Modal |
|---|---|---|
| Déclenchement | `workflow_dispatch` + **matrix** (1 job/clip) | starmap (1 conteneur/clip) |
| Coût | gratuit (repo public) | ~0,0004 $/clip (stream-copy) |
| Rotation token | **non** (gratuit, inutile) | **oui** (comme F01) |
| Budget/alertes | non | oui (`murus-spend`, `/seuil`) |
| En cas d'échec | **demande permission** de basculer sur Modal | — |

**Pas de moteur par défaut** : l'opérateur choisit à chaque job.

---

## Hébergement du lien direct

**Serveur de fichiers Modal** (`modal_files.py`) — Volume `murus-files` + endpoint ASGI.
- `POST /upload` -> `GET /dl/<nom>` rend le vrai fichier (video/mp4).
- Lien : `https://natsudra479--murus-files-api.us-east.modal.run/dl/<nom>`.

Pourquoi pas un hébergeur gratuit : tous échouent depuis Modal (IP datacenter) —
catbox/litterbox = 412, tmpfiles/filebin = page HTML, gofile/pixeldrain = payant.
La solution maison est sous notre contrôle, vrai lien direct, aucun tiers.

---

## Axiomes

1. Moteur choisi à chaque job, pas de défaut.
2. GitHub échoue → le bot **demande** `« Passer sur Modal ? oui/non »` (jamais silencieux).
3. Rotation de token + alertes budget = **Modal uniquement**.
4. Par clip : fichier **et** lien, toujours les deux.
5. Bornes en **secondes**, découpe sur `segment.in` / `segment.out`.
6. YouTube via lien direct non supporté (IP datacenter) — Twitch/Kick OK.
