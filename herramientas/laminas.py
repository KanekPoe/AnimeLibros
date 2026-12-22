#!/usr/bin/env python3
"""Láminas nuevas con Gemini a partir de libros/<libro>/laminas_nuevas.json.

  python laminas.py el_cuervo generar [--laminas i003 i004] [--forzar]
  python laminas.py el_cuervo instalar        # pasa las nuevas a fuente/ilustraciones

La clave va como secreto de red del entorno (el proxy la pone en la petición); aquí no se
lee ninguna clave. Las imágenes quedan en datos/libros/<libro>/laminas_nuevas/ (fuera de git).
«instalar» guarda primero las originales en fuente/ilustraciones_originales/ (una sola vez),
quita el borde de papel que a veces dibuja el modelo y deja cada lámina en 16:9.
"""
import argparse
import base64
import json
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rutas import DATOS  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
URL = "https://generativelanguage.googleapis.com/v1beta/openai/images/generations"


def cargar(libro):
    return json.loads((REPO / "libros" / libro / "laminas_nuevas.json").read_text(encoding="utf-8"))


def prompt(cfg, lam):
    """El cuervo se describe solo en las escenas donde aparece; en las demás se prohíbe."""
    escena = cfg["laminas"][lam]
    ave = cfg.get("cuervo", "") if "raven" in escena.lower() else cfg.get("sin_cuervo", "")
    return f"{cfg['estilo']} {cfg['personajes']} {ave} Scene: {escena}"


def generar_una(cfg, lam, salida: Path, intentos=4):
    cuerpo = dict(model=cfg["modelo"], prompt=prompt(cfg, lam), n=1, size="1792x1024", response_format="b64_json")
    for i in range(intentos):
        req = urllib.request.Request(URL, data=json.dumps(cuerpo).encode(), method="POST",
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Bearer proxy-injected"})   # el proxy pone la clave
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                d = json.loads(r.read())
            if d.get("data"):
                salida.write_bytes(base64.b64decode(d["data"][0]["b64_json"]))
                salida.with_suffix(".txt").write_text(cuerpo["prompt"], encoding="utf-8")
                return lam, "ok"
            motivo = json.dumps(d)[:200]
        except urllib.error.HTTPError as e:
            motivo = f"{e.code}: {e.read()[:200]!r}"
        except (urllib.error.URLError, TimeoutError) as e:
            motivo = str(e)[:200]
        time.sleep(5 * (i + 1))
    return lam, f"falló: {motivo}"


def generar(libro, laminas=None, forzar=False, hilos=3):
    cfg = cargar(libro)
    out = DATOS / "libros" / libro / "laminas_nuevas"; out.mkdir(parents=True, exist_ok=True)
    pend = [l for l in cfg["laminas"] if (not laminas or l in laminas) and (forzar or not (out / f"{l}.png").exists())]
    with ThreadPoolExecutor(hilos) as ex:
        for lam, estado in ex.map(lambda l: generar_una(cfg, l, out / f"{l}.png"), pend):
            print(lam, estado, flush=True)


def _a_16x9(x0, y0, x1, y1):
    w, h = x1 - x0, y1 - y0
    if w / h > 16 / 9:
        d = int(w - h * 16 / 9); x0 += d // 2; x1 = x0 + int(h * 16 / 9)
    else:
        d = int(h - w * 9 / 16); y0 += d // 2; y1 = y0 + int(w * 9 / 16)
    return x0, y0, x1, y1


def sin_borde(im: np.ndarray) -> np.ndarray:
    """Quita el margen de papel claro alrededor del grabado (también el de esquinas redondeadas
    u ovaladas: se cierra hasta que ninguna esquina es papel) y recorta a 16:9."""
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY) if im.ndim == 3 else im
    def rango(perfil, n):
        idx = np.nonzero(perfil < 185)[0]
        return (idx[0], idx[-1] + 1) if len(idx) else (0, n)
    X0, X1 = rango(g.mean(axis=0), g.shape[1]); Y0, Y1 = rango(g.mean(axis=1), g.shape[0])
    for f in np.arange(0.02, 0.16, 0.005):
        mx, my = int(f * (X1 - X0)), int(f * (Y1 - Y0))
        x0, y0, x1, y1 = _a_16x9(X0 + mx, Y0 + my, X1 - mx, Y1 - my)
        c = g[y0:y1, x0:x1]; k = max(4, int(0.03 * c.shape[0]))
        esquinas = [c[:k, :k], c[:k, -k:], c[-k:, :k], c[-k:, -k:]]
        if max(float(e.mean()) for e in esquinas) < 175:
            break
    return c


def instalar(libro):
    cfg = cargar(libro)
    d = DATOS / "libros" / libro
    src, dst, bak = d / "laminas_nuevas", d / "fuente" / "ilustraciones", d / "fuente" / "ilustraciones_originales"
    if not bak.exists():
        shutil.copytree(dst, bak)
    for lam in cfg["laminas"]:
        p = src / f"{lam}.png"
        if not p.exists():
            print(lam, "falta; se queda la original"); continue
        g = sin_borde(cv2.imread(str(p)))
        cv2.imwrite(str(dst / f"{lam}.jpg"), g, [cv2.IMWRITE_JPEG_QUALITY, 95])
        print(lam, g.shape[1], "x", g.shape[0])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("libro"); ap.add_argument("accion", choices=["generar", "instalar"])
    ap.add_argument("--laminas", nargs="*"); ap.add_argument("--forzar", action="store_true")
    a = ap.parse_args()
    generar(a.libro, a.laminas, a.forzar) if a.accion == "generar" else instalar(a.libro)
