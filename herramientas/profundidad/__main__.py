"""python -m profundidad <libro> [--laminas i013 i017] [--forzar]

Prepara los planos de las escenas que piden «profundidad» en su JSON."""
import argparse
import json

from . import planos

ap = argparse.ArgumentParser(prog="profundidad")
ap.add_argument("libro")
ap.add_argument("--laminas", nargs="*")
ap.add_argument("--forzar", action="store_true")
a = ap.parse_args()
for h in planos.libro(a.libro, a.laminas, a.forzar):
    print(json.dumps(h, ensure_ascii=False))
