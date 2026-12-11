# CODEX — Rites de Transformation en Frégates

> **FR** — Ce Codex est le rituel de création. Tout agent de codage (Gemini, Claude, etc.)
> ou humain qui ouvre ce projet DOIT le lire en entier avant d'agir. Il transforme un
> projet en **version light, moderne, découpée en frégates-skills**. Il s'exécute dans
> l'ordre, s'arrête à chaque rite pour validation, et ne conclut que si la Definition of Done
> passe.
>
> **EN** — This Codex is the creation ritual. Any coding agent (Gemini, Claude, etc.) or human
> who opens this project MUST read it fully before acting. It turns a project into a
> **light, modern version split into frigate-skills**. It runs in order, stops at each rite
> for validation, and concludes only if the Definition of Done passes.

---

## 0 · Mandat & Axiomes / Mandate & Axioms

**FR**
1. **Une frégate = un skill = un dossier** `F0X_NOM/` contenant `IN/`, `OUT/`, `CODEBASE/`,
   plus `SKILL.md` et `REFERENCE.md` (toujours présents, même si le projet est petit).
2. **Light** signifie : tout le code exécutable et toute la documentation d'une frégate
   vivent dans `CODEBASE/` et sont décrits par `SKILL.md` + `REFERENCE.md`. Rien d'orphelin,
   rien d'implicite.
3. **Transit validé** : une frégate ne lit que son `IN/` et n'écrit que son `OUT/`. Tout
   échange inter-frégate passe par le gardien (`MRM_CUSTOS.py` quand il est fourni).
4. **Secret jamais dans le code.** Tokens dans variables d'environnement ou coffre.
5. **On ne conclut jamais sans preuve.** Chaque rite produit un artefact vérifiable.
6. **Branche dédiée obligatoire.** Tout projet light créé à partir de ce Codex vit dans
   **sa propre branche** (`codex/light-<nom>`), jamais directement sur `main`/`master`.
   `main` reste intouché jusqu'à validation finale.

**EN**
1. **A frigate = a skill = a folder** `F0X_NAME/` holding `IN/`, `OUT/`, `CODEBASE/`, plus
   `SKILL.md` and `REFERENCE.md` (always present, even for tiny projects).
2. **Light** means: all executable code and all documentation of a frigate live in
   `CODEBASE/` and are described by `SKILL.md` + `REFERENCE.md`. Nothing orphan, nothing
   implicit.
3. **Validated transit**: a frigate reads only its `IN/` and writes only its `OUT/`. All
   inter-frigate exchange goes through the guardian (`MRM_CUSTOS.py` when provided).
4. **Never a secret in code.** Tokens live in environment variables or a vault.
6. **Dedicated branch is mandatory.** Any light project built from this Codex lives in
   **its own branch** (`codex/light-<name>`), never directly on `main`/`master`. `main`
   stays untouched until final validation.
5. **Never conclude without proof.** Each rite yields a verifiable artifact.

---

## 1 · Nomenclature / Naming

**FR**
- Frégate : `F` + numéro à 2 chiffres + `_` + NOM en MAJUSCULES. Ex. `F01_FORRIX`,
  `F02_KROEGER`.
- Skill (frontmatter `name`) : nom de dossier en minuscules avec tirets. Ex.
  `f01-forrix`, `f02-kroeger`.
- Sous-frégate Gemini : `<skill>-gemini` (ex. `f01-dominion-gemini`) avec `SKILL.md` + `references/`.
- Frégate de contrôle : toujours `F00_MASTER_OF_WATCH` (une par projet).
- Les fichiers internes gardent leur nom technique (`f02_core.py`, etc.).
- Les contrats de données sont versionnés : `schema_version: "<domaine>.v1"`.

**EN**
- Frigate: `F` + two-digit number + `_` + UPPERCASE NAME. E.g. `F01_FORRIX`, `F02_KROEGER`.
- Skill (frontmatter `name`): lowercase dashed directory name. E.g. `f01-forrix`.
- Gemini sub-frigate: `<skill>-gemini` (e.g. `f01-dominion-gemini`) with `SKILL.md` + `references/`.
- Control frigate: always `F00_MASTER_OF_WATCH` (one per project).
- Internal files keep their technical name (`f02_core.py`, etc.).
- Data contracts are versioned: `schema_version: "<domain>.v1"`.

---

## 2 · Contrat de frégate / Frigate Contract

**FR** — Chaque frégate a EXACTEMENT cette forme, avec **DEUX versions** du skill :
une **version DEV** (pour l'humain/l'agent qui code) et une **sous-frégate GEMINI** (le skill
que Gemini Chat accepte).

```
F0X_NOM/
├── SKILL.md          # OBLIGATOIRE — version DEV (frontmatter name+description, quoi/pourquoi, E/S, comment lancer)
├── REFERENCE.md      # OBLIGATOIRE — version DEV (contrats, schémas, détails techniques)
├── IN/               # entrées (ce que la frégate consomme)
├── OUT/              # sorties (ce que la frégate produit)
├── CODEBASE/         # tout le code exécutable de la frégate
└── NOM-gemini/       # OBLIGATOIRE — SOUS-FRÉGATE Gemini (nom = <skill>-gemini, comme dans pari)
    ├── SKILL.md      # instructions EXÉCUTABLES DANS LE CHAT Gemini (pas "lance un script")
    └── references/   # OBLIGATOIRE — les contrats/politiques (".md"), lus par Gemini
        ├── CONTRAT_XXX.md
        └── POLITIQUE_XXX.md
```

**Les deux versions ne se confondent pas :**
- **Version DEV** = documentation pour comprendre et maintenir le code (peut dire
  « lance le workflow X »).
- **Version GEMINI** = instructions que Gemini applique **dans la conversation**, sans
  script : tableaux, formules, checklists, verdicts. Elle ne dépend d'aucun exécuteur.

**Frontmatter minimal de `SKILL.md`** (format Agent Skills, DEV et GEMINI) :

```yaml
---
name: f0x-nom
description: Ce que le skill fait et QUAND l'utiliser. Mots-clés déclencheurs inclus.
---
```

Règles : `name` en minuscules/tirets (≤64 car.), `description` non vide (≤1024 car.),
décrit le **quoi** ET le **quand**. `SKILL.md` reste < 500 lignes ; les détails vont dans
`REFERENCE.md` (DEV) ou `references/` (GEMINI).

**EN** — Every frigate has EXACTLY this shape with **TWO skill versions**: a **DEV** version
(for the human/coding agent) and a **GEMINI sub-frigate** (the skill Gemini Chat accepts).
Tree as above. DEV docs may say "run workflow X"; GEMINI instructions run **inside the
chat** (tables, formulas, checklists, verdicts) with no external executor. Gemini
references live in a `references/` **directory**, never a flat file.

---

## 3 · LES SIX RITES / THE SIX RITES

> **Règle d'arrêt / Stop rule** — À la fin de **chaque** rite, l'agent **s'arrête**, écrit
> son résultat dans un fichier sous `CODEX_RITES/` **et** le présente dans le chat. Il ne
> passe au rite suivant **qu'après validation humaine**.
>
> **EN** — At the end of **each** rite, the agent **stops**, writes its result to a file
> under `CODEX_RITES/` **and** shows it in chat. It proceeds to the next rite **only after
> human approval**.

### Rite I · Recensement / Survey
**FR** — **AVANT toute chose** : créer et basculer sur la branche dédiée
`codex/light-<nom>` (jamais sur `main`). Puis inventaire de l'existant : arborescence, code
exécutable, dépendances, points d'entrée, sorties produites, dette visible, secrets en
clair. Produit `CODEX_RITES/01_RECENSEMENT.md`.
**EN** — **First of all**: create and switch to the dedicated branch `codex/light-<name>`
(never on `main`). Then inventory: tree, executable code, dependencies, entry points,
produced outputs, visible debt, plaintext secrets. Produces `CODEX_RITES/01_RECENSEMENT.md`.

### Rite II · Découpe / Partition
**FR** — Identifier les **frontières naturelles** → chaque responsabilité autonome devient
une frégate candidate (`F0X_NOM`). Justifier chaque frontière (entrées/sorties propres).
Produit `CODEX_RITES/02_DECOUPE.md` (tableau frégate ↔ code ↔ entrées ↔ sorties).
**EN** — Find natural boundaries → each autonomous responsibility becomes a candidate
frigate. Justify each boundary. Produces `02_DECOUPE.md`.

### Rite III · Extraction / Extraction
**FR** — Créer les dossiers frégates (`IN/ OUT/ CODEBASE/`), **déplacer** le code concerné
dans `CODEBASE/`, écrire `SKILL.md` et `REFERENCE.md` pour chaque frégate, couper les liens
directs inter-frégates (passer par `OUT/`).
**EN** — Create frigate folders, **move** the relevant code into `CODEBASE/`, write
`SKILL.md` and `REFERENCE.md` per frigate, cut direct cross-frigate links (go through `OUT/`).

### Rite III-bis · Scellement Gemini / Gemini Sealing
**FR** — Pour **chaque** frégate, créer la **sous-frégate Gemini** `NOM-gemini/` avec
`SKILL.md` (instructions exécutables dans le chat, pas « lance un script ») et un dossier
`references/` contenant les contrats/politiques `.md`. La version DEV (`SKILL.md`+
`REFERENCE.md`) reste en place. Voir le modèle pari-fourni (SKILL.md + references/).
**EN** — For **every** frigate, create the **Gemini sub-frigate** `NAME-gemini/` with
`SKILL.md` (chat-executable instructions, not "run a script") and a `references/` directory
holding the `.md` contracts/policies. The DEV version stays in place.

### Rite IV · Allègement / Slimming
**FR** — Retirer le code mort, les dépendances inutiles, les duplications ; moderniser sans
changer le comportement. Documenter chaque retrait dans `REFERENCE.md` (section « Dette »).
**EN** — Remove dead code, unused dependencies, duplicates; modernize without behavior
change. Document each removal in `REFERENCE.md` ("Debt" section).

### Rite V · Scellement / Sealing
**FR** — Figer les contrats de données entre frégates (`schema_version`), valider le transit
avec le gardien si présent (`MRM_CUSTOS.py`), vérifier qu'aucun secret n'est en clair.
**EN** — Freeze inter-frigate data contracts (`schema_version`), validate transit with the
guardian if present, ensure no plaintext secrets.

### Rite VI · Consécration / Consecration
**FR** — Lancer `check_codex.py` (Definition of Done). Écrire `TRACKING/CODEX_LOG.md`
(date, frégates créées, décisions). Commit final. **Ne conclure que si tout est PASS.**
**EN** — Run `check_codex.py` (Definition of Done). Write `TRACKING/CODEX_LOG.md` (date,
frigates created, decisions). Final commit. **Conclude only if all PASS.**

---

## 3-bis · Frégate de contrôle MURUS 24/7 / MURUS Control Frigate

**FR** — **Chaque** projet light possède **UNE** frégate de contrôle `F00_MASTER_OF_WATCH`,
qui rend tout le projet **pilotable depuis Telegram** (quand il ne tourne pas dans Gemini).
Elle **embarque le code MURUS** (bot Telegram → Modal → GitHub Actions) mais avec des
**commandes adaptées à ce projet**.

Structure de `F00_MASTER_OF_WATCH/` :
```
F00_MASTER_OF_WATCH/
├── SKILL.md          # DEV — rôle de contrôle
├── REFERENCE.md      # DEV — commandes, déploiement, secrets
├── CODEBASE/         # bot Telegram + Modal + workflows GitHub Actions (copiés de MURUS)
└── master-of-watch-gemini/
    ├── SKILL.md      # GEMINI — comment piloter (liste des commandes du projet)
    └── references/
        └── COMMANDES.md
```

Règles :
- **Une seule** frégate de contrôle par projet ; elle **pilote les autres une par une**
  (commande `/run F0X`, `/statut`, `/deploy`…).
- **Chaque projet a son PROPRE bot Telegram** : son propre token (`TELEGRAM_BOT_TOKEN`),
  son propre `@pseudo`, son propre secret Modal nommé. **Jamais** partagé avec un autre
  projet ni avec MURUS (deux projets sur le même token = conflit HTTP 409).
- Le **code** Telegram/Modal/Actions est **copié de MURUS** ; seules les **commandes**, les
  **messages** ET le **token/pseudo** changent pour coller au projet.
- 24/7 sans coût fixe : **webhook** Telegram (0 conteneur au repos), comme MURUS.
- Secrets **hors du code** (secret Modal nommé + secrets GitHub Actions).

**EN** — **Every** light project has **ONE** control frigate `F00_MASTER_OF_WATCH` making the
whole project **Telegram-pilotable** (when not running inside Gemini). It **embeds the MURUS
code** (Telegram bot → Modal → GitHub Actions) but with **project-specific commands**. One
control frigate per project; it **drives the others one by one** (`/run F0X`, `/statut`,
`/deploy`…). **Each project has its OWN Telegram bot**: its own token
(`TELEGRAM_BOT_TOKEN`), its own `@username`, its own named Modal secret. **Never** shared
with another project or MURUS (two projects on one token = HTTP 409 conflict). Telegram code
is copied from MURUS; only commands, messages AND token/username change. 24/7 with no fixed
cost via Telegram **webhook**. Secrets never in code.

---

## 4 · Contrat de données / Data Contract

**FR** — Tout fichier échangé entre frégates porte un `schema_version`. Un changement de
schéma incrémente la version. Aucune frégate ne suppose un format non documenté.
**EN** — Every file exchanged between frigates carries a `schema_version`. A schema change
bumps the version. No frigate assumes an undocumented format.

---

## 5 · Definition of Done (vérifiable / machine-checkable)

**FR** — Le rite échoue si `check_codex.py` ne rend pas **PASS** sur ces points :
1. chaque dossier frégate respecte `F0X_NOM`
2. `SKILL.md` présent, non vide, avec frontmatter `name`+`description`
3. `REFERENCE.md` présent et non vide
4. `IN/`, `OUT/`, `CODEBASE/` présents
5. **sous-frégate Gemini** `<nom>-gemini/SKILL.md` + dossier `references/` (non vide) présents
6. au moins un `schema_version` déclaré dans les sorties/`REFERENCE.md`
7. aucun secret évident en clair (motifs : `ghp_`, `sk-`, `ak-`, `as-`, `token=`, `password=`)
8. frégate de contrôle **`F00_MASTER_OF_WATCH`** présente (avec son skill Gemini)
9. `TRACKING/CODEX_LOG.md` présent

**EN** — The rite fails unless `check_codex.py` returns **PASS** on these points (same list,
including the per-frigate Gemini sub-frigate and the `F00_MASTER_OF_WATCH` control frigate).

---

## 6 · Anti-patterns (interdit / forbidden)

**FR** — Monolithe non découpé · dépendances cachées · secrets en clair · frégate qui lit
directement le `CODEBASE/` d'une autre · conclure sans `check_codex.py` · sauter un rite
sans validation.
**EN** — Unpartitioned monolith · hidden dependencies · plaintext secrets · a frigate
reading another's `CODEBASE/` directly · concluding without `check_codex.py` · skipping a
rite without approval.

---

---

## 8 · Étanchéité des mondes / Anti-redondance

**FR** — Chaque capacité a **un seul propriétaire**. Deux skills — ou deux mondes-forge —
ne doivent **jamais** faire la même chose. Un monde ne partage pas ses skills avec un
autre monde : s'il a besoin de la même fonction, il en fait **sa propre copie** chez lui.
Aucun monde n'appelle la frégate d'un autre monde pour une tâche qu'il peut porter.

| Monde | Propriétaire de la transcription | Règle |
|---|---|---|
| YOUTUBE | sa brique dans `PERTURABO/YOUTUBE` (`F01_SENTINEL/libs/SCRIBE.py`) | ne pas appeler F01_FORRIX de MURUS |
| MURUS / OMNIS | sa brique dans MURUS (`F01_FORRIX`) | ne pas appeler le monde YouTube |
| CRUSADER | sa brique (`F01_GRIMALDUS`) | ne pas réutiliser celle de YouTube |

**Conséquence** : chaque monde reste **étanche**. Si le monde YouTube a besoin de Whisper,
il le fait **de son côté**. Le bras armé reçoit le `timing.json` du cerveau, il ne transcrit
pas à la place du cerveau. Deux mondes ne peuvent jamais « se criser » (se disputer la même
fonction).

**EN** — Every capability has **one owner**. Two skills — or two worlds — must never do
the same thing. A world never borrows another world's frigate: it makes its **own copy**
inside its own world. No world calls another world's frigate for a task it can own.

**Anti-pattern interdit** : partager un skill entre deux mondes, appeler la frégate d'un
autre monde, dupliquer une fonction sans la déclarer comme copie locale du monde.

---

_Fin du Codex / End of Codex._
