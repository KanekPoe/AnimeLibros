"""BiRefNet (versión ONNX de rembg) con el mismo preprocesado que rembg, sin el paquete."""
from __future__ import annotations

import numpy as np
from PIL import Image

from . import modelos

_SES = None


def _sesion():
    global _SES
    if _SES is None:
        import onnxruntime as ort
        o = ort.SessionOptions(); o.intra_op_num_threads = 2
        o.enable_cpu_mem_arena = False; o.enable_mem_pattern = False; o.log_severity_level = 3
        _SES = ort.InferenceSession(str(modelos.ruta("birefnet")), o, providers=["CPUExecutionProvider"])
    return _SES


def mascara(gris: np.ndarray) -> np.ndarray:
    """Probabilidad de primer plano (0..1, float32) de un recorte en gris uint8."""
    ses = _sesion()
    im = Image.fromarray(gris).convert("RGB").resize((1024, 1024), Image.LANCZOS)
    px = np.asarray(im)
    niveles = np.arange(256, dtype=np.float64) / max(px.max(), 1e-6)
    x = np.empty((1, 3, 1024, 1024), np.float32)
    for c, (m, s) in enumerate(zip((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))):
        x[0, c] = ((niveles - m) / s).astype(np.float32)[px[:, :, c]]
    out = ses.run(None, {ses.get_inputs()[0].name: x})[0][0, 0]
    p = 1 / (1 + np.exp(-out))
    p = (p - p.min()) / max(p.max() - p.min(), 1e-6)
    r = Image.fromarray((p * 255).astype(np.uint8)).resize((gris.shape[1], gris.shape[0]), Image.LANCZOS)
    return np.asarray(r, np.float32) / 255
