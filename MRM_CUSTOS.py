"""
MRM_CUSTOS.py — Gardien de Flotte MURUS
=======================================
Valide les fichiers IN/ et OUT/ de chaque fregate avant et apres tout transfert.
Stdlib uniquement — aucune dependance externe.

Usage:
    python MRM_CUSTOS.py --frigate F01 --mode check-in
    python MRM_CUSTOS.py --frigate F01 --mode check-out
    python MRM_CUSTOS.py --frigate F01 --mode check-in --root /chemin/MURUS

Exit codes:
    0 = VALIDATION OK
    1 = VICTORIA FAIL
"""

import argparse
import json
import os
import sys

# ─── Configuration ────────────────────────────────────────────────────────────

DEFAULT_ROOT = os.path.dirname(os.path.abspath(__file__))

# Manifeste de validation par fregate et par mode.
# "check-out"  : ce que la fregate recoit (IN/) doit etre present et valide.
# "check-in"   : ce que la fregate produit (OUT/) doit etre present et valide.
MANIFEST = {
    "F01": {
        "check-out": {
            "note": "entrees acceptees : URL (via bot), fichier <20Mo, transcript colle. Pas de fichier obligatoire sur disque.",
            "files": [],
        },
        "check-in": {
            "files": [
                {"path": "F01_FORRIX/OUT/transcript.json",
                 "type": "json",
                 "required_keys": ["schema_version", "words", "cues"]},
            ]
        },
    },
    "F02": {
        "check-out": {
            "note": "entrees : lien VOD + JSON murus-v2-gemini (via bot). Pas de fichier obligatoire sur disque.",
            "files": [],
        },
        "check-in": {
            "note": "produit des clips .mp4 + liens catbox (pas de fichier unique sur disque).",
            "files": [],
        },
    },
}


# ─── Validation ───────────────────────────────────────────────────────────────

def _fail(msg):
    print(f"  [FAIL] {msg}")
    return False


def _ok(msg):
    print(f"  [ OK ] {msg}")
    return True


def check_file(root, spec):
    path = os.path.join(root, spec["path"])
    rel = spec["path"]
    if not os.path.isfile(path):
        return _fail(f"absent : {rel}")
    size = os.path.getsize(path)
    min_size = spec.get("min_size", 1)
    if size < min_size:
        return _fail(f"trop petit : {rel} ({size} < {min_size} octets)")
    ftype = spec.get("type")
    if ftype == "json":
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as exc:
            return _fail(f"JSON invalide : {rel} ({exc})")
        for key in spec.get("required_keys", []):
            if key not in data:
                return _fail(f"cle manquante '{key}' dans {rel}")
        # verif specifique transcript : words non vide
        if "words" in data and not data["words"]:
            return _fail(f"'words' vide dans {rel}")
    return _ok(f"{rel} ({size} octets)")


def validate(root, frigate, mode):
    print(f"MURUS · fregate {frigate} · {mode}")
    entry = MANIFEST.get(frigate)
    if not entry:
        return _fail(f"fregate inconnue : {frigate}")
    rules = entry.get(mode)
    if not rules:
        return _fail(f"mode inconnu : {mode}")

    if rules.get("note"):
        print(f"  (info) {rules['note']}")

    results = []
    for spec in rules.get("files", []):
        results.append(check_file(root, spec))
    for d in rules.get("dirs", []):
        path = os.path.join(root, d)
        results.append(_ok(f"{d}/") if os.path.isdir(path) else _fail(f"dossier absent : {d}"))

    if not results:
        print("  (aucune regle a valider)")
        return True
    return all(results)


def main():
    ap = argparse.ArgumentParser(description="Gardien de flotte MURUS")
    ap.add_argument("--frigate", required=True, help="F01, F02, ...")
    ap.add_argument("--mode", required=True, choices=["check-in", "check-out"])
    ap.add_argument("--root", default=DEFAULT_ROOT, help="racine MURUS (defaut: ce dossier)")
    args = ap.parse_args()

    ok = validate(args.root, args.frigate, args.mode)
    print()
    if ok:
        print("VICTORIA — validation OK")
        return 0
    print("VICTORIA FAIL — validation echouee")
    return 1


if __name__ == "__main__":
    sys.exit(main())
