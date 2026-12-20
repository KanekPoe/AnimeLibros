"""Modelos de recorte: solo de cuentas oficiales, con huella sha256 verificada.

- SAM 3 (facebookresearch, huggingface.co/facebook/sam3): segmentación por texto. Su
  descarga tiene acceso restringido (hay que aceptar la licencia con una cuenta y usar
  un token), así que solo se usa si ya está en datos/modelos_ia/sam3/.
- BiRefNet general lite (danielgatis/rembg, la versión ONNX que usa rembg): primer plano
  de un recorte de la lámina.
- LaMa (opencv/inpainting_lama, ONNX para cv2.dnn): relleno del hueco que deja una pieza.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rutas import DATOS  # noqa: E402

DIR = DATOS / "modelos_ia"
MODELOS = {
    "birefnet": dict(
        archivo="birefnet-general-lite.onnx",
        url="https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx",
        sha256="5600024376f572a557870a5eb0afb1e5961636bef4e1e22132025467d0f03333"),
    "lama": dict(
        archivo="inpainting_lama_2025jan.onnx",
        url="https://huggingface.co/opencv/inpainting_lama/resolve/main/inpainting_lama_2025jan.onnx",
        sha256="7df918ac3921d3daf0aae1d219776cf0dc4e4935f035af81841b40adcf74fdf2"),
}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def ruta(nombre: str, descargar: bool = True) -> Path:
    m = MODELOS[nombre]
    p = DIR / m["archivo"]
    if not p.exists():
        if not descargar:
            raise FileNotFoundError(p)
        DIR.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        subprocess.run(["curl", "-fsSL", "-o", str(tmp), m["url"]], check=True)
        if sha256(tmp) != m["sha256"]:
            tmp.unlink()
            raise RuntimeError(f"la huella de {m['archivo']} no coincide; no se usa")
        tmp.rename(p)
    return p


def sam3_disponible() -> bool:
    return (DIR / "sam3").is_dir() and any((DIR / "sam3").glob("*.safetensors"))
