"""Rutas del proyecto, configurables por variables de entorno.

En la T440s los valores por defecto apuntan a /mnt/contenido. En otro equipo (por
ejemplo el entorno en la nube de Claude Code) se exportan:
  ANIMALIBROS_DATOS        raíz del almacén (libros/, publicar/, ...)
  ANIMALIBROS_MODELOS_VOZ  carpeta con kokoro/kokoro-v1.0.onnx y kokoro/voices-v1.0.bin
herramientas/entorno.sh las define a partir de la carpeta del repo.
"""
import os
from pathlib import Path

DATOS = Path(os.environ.get("ANIMALIBROS_DATOS", "/mnt/contenido/animalibros"))
MODELOS_VOZ = Path(os.environ.get("ANIMALIBROS_MODELOS_VOZ", "/mnt/contenido/modelos_voz"))
PUBLICAR = DATOS / "publicar"
