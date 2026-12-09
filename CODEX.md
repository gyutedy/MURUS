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
- Les fichiers internes gardent leur nom technique (`f02_core.py`, etc.).
- Les contrats de données sont versionnés : `schema_version: "<domaine>.v1"`.

**EN**
- Frigate: `F` + two-digit number + `_` + UPPERCASE NAME. E.g. `F01_FORRIX`, `F02_KROEGER`.
- Skill (frontmatter `name`): lowercase dashed directory name. E.g. `f01-forrix`.
- Internal files keep their technical name (`f02_core.py`, etc.).
- Data contracts are versioned: `schema_version: "<domain>.v1"`.

---

## 2 · Contrat de frégate / Frigate Contract

**FR** — Chaque frégate a EXACTEMENT cette forme :

```
F0X_NOM/
├── SKILL.md         # OBLIGATOIRE — frontmatter name+description, quoi/pourquoi, entrées/sorties, comment lancer
├── REFERENCE.md     # OBLIGATOIRE — contrats de données, schémas, détails techniques, tableaux
├── IN/              # entrées (ce que la frégate consomme)
├── OUT/             # sorties (ce que la frégate produit)
└── CODEBASE/        # tout le code exécutable de la frégate
```

**Frontmatter minimal de `SKILL.md`** (format Agent Skills) :

```yaml
---
name: f0x-nom
description: Ce que le skill fait et QUAND l'utiliser. Mots-clés déclencheurs inclus.
---
```

Règles : `name` en minuscules/tirets (≤64 car.), `description` non vide (≤1024 car.),
décrit le **quoi** ET le **quand**. `SKILL.md` reste < 500 lignes ; les détails vont dans
`REFERENCE.md`.

**EN** — Every frigate has EXACTLY this shape (same tree). `SKILL.md` frontmatter must
contain `name` and `description`; `description` states **what** the skill does and **when**
to use it. Keep `SKILL.md` under 500 lines; put detail in `REFERENCE.md`.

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

## 4 · Contrat de données / Data Contract

**FR** — Tout fichier échangé entre frégates porte un `schema_version`. Un changement de
schéma incrémente la version. Aucune frégate ne suppose un format non documenté.
**EN** — Every file exchanged between frigates carries a `schema_version`. A schema change
bumps the version. No frigate assumes an undocumented format.

---

## 5 · Definition of Done (vérifiable / machine-checkable)

**FR** — Le rite échoue si `check_codex.py` ne rend pas **PASS** sur ces 7 points :
1. chaque dossier frégate respecte `F0X_NOM`
2. `SKILL.md` présent, non vide, avec frontmatter `name`+`description`
3. `REFERENCE.md` présent et non vide
4. `IN/`, `OUT/`, `CODEBASE/` présents
5. au moins un `schema_version` déclaré dans les sorties/`REFERENCE.md`
6. aucun secret évident en clair (motifs : `ghp_`, `sk-`, `ak-`, `as-`, `token=`, `password=`)
7. `TRACKING/CODEX_LOG.md` présent

**EN** — The rite fails unless `check_codex.py` returns **PASS** on these 7 points (same
list). The script ships with this Codex.

---

## 6 · Anti-patterns (interdit / forbidden)

**FR** — Monolithe non découpé · dépendances cachées · secrets en clair · frégate qui lit
directement le `CODEBASE/` d'une autre · conclure sans `check_codex.py` · sauter un rite
sans validation.
**EN** — Unpartitioned monolith · hidden dependencies · plaintext secrets · a frigate
reading another's `CODEBASE/` directly · concluding without `check_codex.py` · skipping a
rite without approval.

---

_Fin du Codex / End of Codex._
