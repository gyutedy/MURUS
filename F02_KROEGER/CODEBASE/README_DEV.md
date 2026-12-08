# F02 KROEGER — README DEV
## Découpe de clips depuis une VOD → clip.mp4 + lien (Telegram)

---

## Rôle

KROEGER consomme le JSON de découpe (`murus-v2-gemini`, produit par le pipeline
externe) + un lien VOD, et **découpe chaque clip** puis l'envoie sur Telegram
(**fichier** `.mp4` **+ lien direct** catbox).

Deux moteurs interchangeables, choisis **à chaque job** :
- **GitHub Actions** (gratuit, matrix 1 job/clip)
- **Modal** (payant, rapide, budget + rotation comme F01)

---

## Flux opérateur (Telegram)

```
/decoupe <github|modal> <vod_url>
   -> puis envoyer le JSON de découpe (.json ou collé)
   -> le bot découpe, envoie chaque clip (fichier + lien)
   -> si GitHub échoue : le bot demande « passer sur Modal ? /oui /non »
```

---

## Inputs / Outputs

```
F02_KROEGER/
├── IN/                     ← JSON de découpe + lien VOD (via bot)
├── OUT/                    ← clips .mp4 + URLs catbox
└── CODEBASE/
    ├── f02_core.py         ← parse + validation JSON (pur, testable)
    ├── f02_clip.py         ← download-section + ffmpeg + upload catbox
    ├── f02_ci.py           ← runner GitHub Actions (1 clip/job)
    ├── f02_github.py       ← déclenche/suit le workflow GitHub
    ├── f02_bot.py          ← bot Telegram (orchestration)
    ├── modal_clip.py       ← exécuteur Modal (starmap 1 conteneur/clip)
    ├── modal_bot02.py      ← app Modal du bot
    └── CONTRAT_F02.md      ← contrat de données détaillé
```

Workflow GitHub : `../../.github/workflows/f02_clip.yml` (matrix).

---

## Modules

| Module | Rôle |
|--------|------|
| `f02_core.py` | `build_tasks(payload, vod_url)` → liste de tâches validées |
| `f02_clip.py` | `run_task(task)` → download-section → `ffmpeg -c copy` → catbox |
| `f02_ci.py` | runner CI : `run_task` + envoi Telegram + artefact JSON |
| `f02_github.py` | `dispatch` + `wait` du workflow matrix |
| `f02_bot.py` | commandes Telegram, choix moteur, bascule après échec |
| `modal_clip.py` | `run_clips.remote(payload, vod_url)` → starmap Modal |

---

## Découpe technique

```
yt-dlp --download-sections "*IN-OUT"     # SEULEMENT le segment
  → ffmpeg -t (OUT-IN) -c copy            # découpe exacte, pas de ré-encode
  → catbox.moe (upload)                   # lien direct
  → Telegram (fichier .mp4 + lien)
```

- `-c copy` par défaut (rapide). Ré-encodage 720p seulement si > 200 Mo (limite catbox).
- Jamais de VOD entière (egress + temps explosent).

---

## Coût (Modal, vérifié)

| Méthode | $/clip | Clips pour 1 $ |
|---|---|---|
| stream-copy | ~0,0004 $ | ~2400 |
| ré-encode léger | ~0,001 $ | ~1000 |

GitHub Actions : **gratuit** sur repo public (pas de rotation de token).

---

## Déploiement

```bash
# exécuteur Modal
python -m modal deploy modal_clip.py

# bot F02
python -m modal deploy modal_bot02.py

# GitHub : le workflow f02_clip.yml est déjà dans .github/workflows/
# secret repo requis : TELEGRAM_BOT_TOKEN (Settings -> Secrets -> Actions)
# secret modal requis : GITHUB_TOKEN (dans le secret nomme murus-telegram)
```

---

## Contrat

Voir `CONTRAT_F02.md` pour le schéma complet du JSON `murus-v2-gemini`.
