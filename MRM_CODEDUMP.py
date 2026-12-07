"""
MRM_CODEDUMP.py — Snapshot du codebase MURUS
============================================
Produit un fichier texte unique contenant tout le code des fregates, pour
archivage ou passage a un autre agent. Stdlib uniquement.

Usage:
    python MRM_CODEDUMP.py                     # ecrit TRACKING/MURUS_CODEDUMP.txt
    python MRM_CODEDUMP.py --out dump.txt
"""

import argparse
import os
import sys

DEFAULT_ROOT = os.path.dirname(os.path.abspath(__file__))

# dossiers/extension a inclure
INCLUDE_EXT = {".py", ".js", ".toml", ".md", ".json", ".html"}
SKIP_DIRS = {".git", "__pycache__", ".wrangler", "node_modules", "OUT"}


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in sorted(filenames):
            ext = os.path.splitext(fn)[1].lower()
            if ext in INCLUDE_EXT:
                yield os.path.join(dirpath, fn)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--out", default=os.path.join(DEFAULT_ROOT, "TRACKING", "MURUS_CODEDUMP.txt"))
    args = ap.parse_args()

    chunks = []
    total = 0
    for path in walk(args.root):
        rel = os.path.relpath(path, args.root)
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                content = fh.read()
        except Exception as exc:
            content = f"<lecture impossible : {exc}>"
        chunks.append(f"{'=' * 70}\n{rel}\n{'=' * 70}\n{content}\n")
        total += 1

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write("MURUS — CODE DUMP\n")
        fh.write(f"{total} fichiers\n\n")
        fh.write("\n".join(chunks))
    print(f"CODEDUMP : {total} fichiers -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
