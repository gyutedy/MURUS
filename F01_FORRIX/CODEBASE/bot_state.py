#!/usr/bin/env python3
"""bot_state.py — persistance de l'etat du bot entre messages (mode webhook).

POURQUOI
    En polling, le bot vit en continu : son `state` en memoire survit d'un
    message a l'autre. En webhook, chaque message = une invocation Modal
    potentiellement neuve : la memoire est perdue. Il faut donc persister
    l'etat dans un modal.Dict pour que :
      - /decoupe memorise le moteur + le lien, utilises par le JSON suivant ;
      - /langue, /chunks persistent ;
      - le "pending" apres echec GitHub survive a /oui.

On ne persiste QUE les cles utiles (pas busy/last, transitoires).
"""
from __future__ import annotations

import modal

# cles a persister par frégate
F01_KEYS = ("language", "chunks", "last", "busy")
F02_KEYS = ("engine", "vod_url", "pending", "busy")


def _d(name: str):
    return modal.Dict.from_name(name, create_if_missing=True)


def hydrate(state: dict, name: str, keys) -> None:
    """Charge les cles persistees dans `state` (les defauts restent sinon)."""
    try:
        d = _d(name)
        for k in keys:
            v = d.get(k)
            if v is not None:
                state[k] = v
    except Exception as exc:
        print("[bot_state] hydrate:", exc, flush=True)


def flush(state: dict, name: str, keys) -> None:
    """Sauve les cles de `state` dans le Dict."""
    try:
        d = _d(name)
        for k in keys:
            try:
                d.put(k, state.get(k))
            except Exception:
                pass
    except Exception as exc:
        print("[bot_state] flush:", exc, flush=True)
