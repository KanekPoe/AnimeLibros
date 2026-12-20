"""LaMa (ONNX de opencv/inpainting_lama) para rellenar solo el hueco de una pieza."""
from __future__ import annotations

import cv2
import numpy as np

from . import modelos

_NET = None


def _red():
    """Sesión de onnxruntime (usa menos memoria que cv2.dnn con este modelo)."""
    global _NET
    if _NET is None:
        import onnxruntime as ort
        o = ort.SessionOptions(); o.intra_op_num_threads = 2
        o.enable_cpu_mem_arena = False; o.enable_mem_pattern = False; o.log_severity_level = 3
        _NET = ort.InferenceSession(str(modelos.ruta("lama")), o, providers=["CPUExecutionProvider"])
    return _NET


def rellenar(gris: np.ndarray, hueco: np.ndarray, contexto: float = 1.0) -> np.ndarray:
    """Rellena `hueco` (uint8 >0) en `gris` (uint8). Trabaja en una ventana cuadrada alrededor
    del hueco (con contexto) a 512 px y pega el resultado solo dentro del hueco, con borde suave."""
    ys, xs = np.nonzero(hueco)
    if len(ys) == 0:
        return gris.copy()
    H, W = gris.shape
    cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
    lado = int(max(xs.max() - xs.min(), ys.max() - ys.min()) * (1 + 2 * contexto)) + 16
    lado = min(max(lado, 160), max(H, W))
    x0 = int(min(max(cx - lado / 2, 0), max(W - lado, 0))); y0 = int(min(max(cy - lado / 2, 0), max(H - lado, 0)))
    x1, y1 = min(W, x0 + lado), min(H, y0 + lado)
    sub = gris[y0:y1, x0:x1]; m = hueco[y0:y1, x0:x1]
    rgb = cv2.cvtColor(sub, cv2.COLOR_GRAY2BGR)
    ses = _red()
    img = cv2.dnn.blobFromImage(rgb, 1 / 255.0, (512, 512), (0, 0, 0), False, False)
    mb = (cv2.dnn.blobFromImage(m, 1.0, (512, 512), (0,), False, False) > 0).astype(np.float32)
    out = ses.run(None, {"image": img, "mask": mb})[0][0].transpose(1, 2, 0)
    out = np.clip(out, 0, 255).astype(np.uint8)
    out = cv2.resize(cv2.cvtColor(out, cv2.COLOR_BGR2GRAY), (x1 - x0, y1 - y0), interpolation=cv2.INTER_CUBIC)
    # el grabado tiene rayado fino que LaMa a 512 px suaviza: se devuelve un poco de grano
    alfa = cv2.GaussianBlur((m > 0).astype(np.float32), (0, 0), 1.5)
    res = gris.copy()
    res[y0:y1, x0:x1] = np.clip(sub * (1 - alfa) + out * alfa, 0, 255).astype(np.uint8)
    return res
