"""Depth Anything V2 Small (depth-anything/Depth-Anything-V2-Small-hf, Apache-2.0).

La cuenta oficial publica los pesos en safetensors, no en ONNX; el ONNX se exporta una sola
vez desde esos pesos con exportar.py (pide torch, que no hace falta para lo demás).
Entrada fija de 518×518: la lámina se rellena a cuadrado con bordes reflejados, así no se
deforma. Solo Small: Base/Large tienen licencia no comercial.
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rutas import DATOS  # noqa: E402

REPO_HF = "depth-anything/Depth-Anything-V2-Small-hf"
REVISION = "5426e4f0f36572d16453bbda7a8389317b1bef99"
SHA_PESOS = "3152477ce0d8d6978d76b995120de97cb5b928701fd0f817769f59e249a16b70"     # model.safetensors
SHA_ONNX = "d8e0ec55f52a95cd9d0aff56ad201c1bfccd72d5c752ae16c0f4a6432bf05ab4"      # export con torch 2.16
RUTA = DATOS / "modelos_ia" / "depth_anything_v2_small" / "depth_anything_v2_small.onnx"
LADO = 518

_SES = None


def _sesion():
    global _SES
    if _SES is None:
        if not RUTA.exists():
            raise FileNotFoundError(f"{RUTA}: falta el modelo; ver herramientas/profundidad/LEEME.md (exportar.py)")
        import onnxruntime as ort
        o = ort.SessionOptions(); o.intra_op_num_threads = 2
        o.enable_cpu_mem_arena = False; o.enable_mem_pattern = False; o.log_severity_level = 3
        _SES = ort.InferenceSession(str(RUTA), o, providers=["CPUExecutionProvider"])
    return _SES


def profundidad(gris: np.ndarray) -> np.ndarray:
    """Profundidad relativa (float32, 0 = lejos, 1 = cerca) del tamaño de `gris` (uint8)."""
    H, W = gris.shape
    L = max(H, W)
    py, px = (L - H) // 2, (L - W) // 2
    cuad = cv2.copyMakeBorder(gris, py, L - H - py, px, L - W - px, cv2.BORDER_REFLECT_101)
    im = cv2.resize(cuad, (LADO, LADO), interpolation=cv2.INTER_CUBIC).astype(np.float32) / 255
    x = np.stack([(im - m) / s for m, s in zip((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))])[None]
    d = _sesion().run(None, {"image": x.astype(np.float32)})[0][0]
    d = cv2.resize(d, (L, L), interpolation=cv2.INTER_CUBIC)[py:py + H, px:px + W]
    lo, hi = np.percentile(d, 1), np.percentile(d, 99)
    return np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)
