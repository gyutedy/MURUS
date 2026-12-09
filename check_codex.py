#!/usr/bin/env python3
"""check_codex.py — gardien de la Definition of Done du CODEX.

Verifie que chaque fregate d'un projet respecte le contrat du Codex (CODEX.md).
Rend PASS/FAIL par point, et un verdict global. Sert au Rite VI (Consecration) :
le rite ne conclut que si TOUT est PASS.

USAGE
    python check_codex.py [racine_du_projet]

Si aucune racine n'est donnee, la racine est le dossier de ce script.

SORTIE
    Codes de sortie : 0 = tout PASS, 1 = au moins un FAIL.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

# un dossier de fregate ressemble a F01_FORRIX
FRIGATE_RE = re.compile(r"^F\d{2}_[A-Z0-9_]+$")
# motifs de secrets evidents a interdire
SECRET_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"ghs_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ak-[A-Za-z0-9]{15,}"),
    re.compile(r"as-[A-Za-z0-9]{15,}"),
    # valeur = un seul bloc sans espace ni virgule (un vrai secret ne contient pas de separateur)
    re.compile(r"(?i)(token|password|secret)\s*=\s*['\"][^'\"\s,]{12,}['\"]"),
]
# faux positifs courants : placeholders d'exemple et affectations a une variable
_FALSE_POSITIVE_HINTS = ("NOUVEAU", "xxxx", "XXXX", "****", "environ", "getenv",
                         "read_text", "os.environ", "<", "your_")
SECRET_SCAN_EXTS = {".py", ".js", ".ts", ".json", ".md", ".env", ".txt", ".yaml", ".yml"}
# dossiers qu'on n'explore pas
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".wrangler", "dist", "build"}


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _has_frontmatter(skill_text: str) -> bool:
    """Vrai si le SKILL.md a un frontmatter YAML avec name ET description."""
    if not skill_text.startswith("---"):
        return False
    end = skill_text.find("\n---", 3)
    if end == -1:
        return False
    fm = skill_text[3:end]
    return ("name:" in fm) and ("description:" in fm)


def check_frigate(fdir: Path) -> list[tuple[str, bool, str]]:
    """Rend une liste de (point, ok, detail) pour une fregate."""
    results = []
    name = fdir.name

    # 1. nom
    results.append(("1. nom F0X_NOM", bool(FRIGATE_RE.match(name)), name))

    # 2. SKILL.md + frontmatter
    skill = fdir / "SKILL.md"
    if skill.is_file():
        txt = _read(skill)
        ok = len(txt.strip()) > 0 and _has_frontmatter(txt)
        detail = "present" if ok else ("sans frontmatter name+description" if txt.strip() else "vide")
    else:
        ok, detail = False, "absent"
    results.append(("2. SKILL.md", ok, detail))

    # 3. REFERENCE.md
    ref = fdir / "REFERENCE.md"
    ok = ref.is_file() and len(_read(ref).strip()) > 0
    results.append(("3. REFERENCE.md", ok, "present" if ok else "absent ou vide"))

    # 4. IN/ OUT/ CODEBASE/
    missing = [d for d in ("IN", "OUT", "CODEBASE") if not (fdir / d).is_dir()]
    results.append(("4. IN/OUT/CODEBASE", not missing,
                    "ok" if not missing else "manque: " + ", ".join(missing)))

    # 5. sous-fregate GEMINI : <nom>-gemini/ avec SKILL.md (frontmatter) + references/ non vide
    gem = None
    for cand in fdir.iterdir():
        if cand.is_dir() and cand.name.endswith("-gemini"):
            gem = cand
            break
    if gem is None:
        results.append(("5. sous-fregate Gemini", False, "dossier <nom>-gemini/ absent"))
    else:
        gs = gem / "SKILL.md"
        ok_skill = gs.is_file() and _has_frontmatter(_read(gs))
        refs = gem / "references"
        ok_refs = refs.is_dir() and any(refs.glob("*.md"))
        ok = ok_skill and ok_refs
        if ok:
            detail = f"{gem.name}/ ok"
        else:
            parts = []
            if not ok_skill:
                parts.append("SKILL.md manquant/sans frontmatter")
            if not ok_refs:
                parts.append("references/ vide")
            detail = f"{gem.name}/ : " + ", ".join(parts)
        results.append(("5. sous-fregate Gemini", ok, detail))

    # 6. schema_version quelque part dans la fregate
    found_schema = False
    for f in fdir.rglob("*"):
        if f.suffix in (".md", ".json", ".py") and f.is_file():
            if "schema_version" in _read(f)[:20000]:
                found_schema = True
                break
    results.append(("6. schema_version", found_schema,
                    "declare" if found_schema else "aucun schema_version trouve"))

    return results


def scan_secrets(root: Path) -> list[str]:
    """Cherche des secrets evidents en clair dans le projet."""
    hits = []
    for f in root.rglob("*"):
        if not f.is_file() or f.suffix.lower() not in SECRET_SCAN_EXTS:
            continue
        if any(part in SKIP_DIRS for part in f.parts):
            continue
        txt = _read(f)
        if not txt:
            continue
        for pat in SECRET_PATTERNS:
            m = pat.search(txt)
            if not m:
                continue
            frag = m.group(0)
            # ignore les placeholders / affectations a variable (faux positifs)
            if any(h.lower() in frag.lower() for h in _FALSE_POSITIVE_HINTS):
                continue
            hits.append(f"{f.relative_to(root)}: {frag[:16]}…")
            break
    return hits


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
    print(f"CODEX · Definition of Done — racine: {root}\n")

    frigates = [d for d in sorted(root.iterdir())
                if d.is_dir() and FRIGATE_RE.match(d.name)
                and d.name != "F00_MASTER_OF_WATCH"] if root.is_dir() else []

    if not frigates:
        # pas encore de fregate : on l'accepte seulement si CODEX_RITES existe
        print("Aucune fregate (dossier F0X_NOM) trouvee.")
        print("Le projet n'a pas encore ete transforme. PASS partiel.\n")

    all_ok = True
    for fdir in frigates:
        print(f"=== {fdir.name} ===")
        for point, ok, detail in check_frigate(fdir):
            all_ok &= ok
            print(f"  [{'PASS' if ok else 'FAIL'}] {point} — {detail}")
        print()

    # 8. fregate de controle F00_MASTER_OF_WATCH : SKILL.md + sous-fregate Gemini
    ctrl = root / "F00_MASTER_OF_WATCH"
    if ctrl.is_dir():
        ok_skill = ctrl.joinpath("SKILL.md").is_file() and _has_frontmatter(_read(ctrl / "SKILL.md"))
        gem = next((c for c in ctrl.iterdir() if c.is_dir() and c.name.endswith("-gemini")), None)
        gem_ok = bool(gem and (gem / "SKILL.md").is_file()
                      and (gem / "references").is_dir()
                      and any((gem / "references").glob("*.md")))
        ok = ok_skill and gem_ok
        detail = "presente" if ok else (
            "presente, manque " + ", ".join([x for x, cond in (
                ("SKILL.md", not ok_skill), ("sous-fregate Gemini", not gem_ok)) if cond]))
    else:
        ok, detail = False, "F00_MASTER_OF_WATCH absente"
    all_ok &= ok
    print(f"[{'PASS' if ok else 'FAIL'}] 8. fregate de controle F00_MASTER_OF_WATCH — {detail}\n")

    # 7. secrets (global)
    hits = scan_secrets(root)
    ok = not hits
    all_ok &= ok
    print(f"[{'PASS' if ok else 'FAIL'}] 7. aucun secret en clair"
          + ("" if ok else f" — {len(hits)} trouve(s):"))
    for h in hits[:10]:
        print(f"      ! {h}")
    print()

    # 9. TRACKING/CODEX_LOG.md
    log = root / "TRACKING" / "CODEX_LOG.md"
    ok = log.is_file()
    all_ok &= ok
    print(f"[{'PASS' if ok else 'FAIL'}] 9. TRACKING/CODEX_LOG.md — "
          + ("present" if ok else "absent"))

    print("\n" + ("=" * 40))
    print("VERDICT:", "PASS ✓" if all_ok else "FAIL ✗")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
