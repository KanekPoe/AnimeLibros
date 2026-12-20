"""python -m boca <carpeta del libro en datos/>  → <libro>/audio/voz/boca.json"""
import sys
from pathlib import Path

from .rhubarb import generar

print(generar(Path(sys.argv[1])))
