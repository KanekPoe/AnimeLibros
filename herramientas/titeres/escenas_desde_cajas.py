#!/usr/bin/env python3
"""Escenas de títeres a partir de cajas aproximadas (libros/<libro>/anotaciones_laminas.json).

Para cada figura se busca su contorno con BiRefNet dentro de su caja y se guarda como polígono
en escenas/<lámina>.json, así producción sigue recortando como siempre (polígonos, sin IA).
- hombre: el cuerpo (sin la cabeza, salvo el cuello) respira.
- cabeza: la parte del contorno del hombre dentro de su caja, hija del cuerpo, cabecea y
  reacciona a los golpes; su hueco se rellena.
- cuervo: posado se balancea y cabecea y reacciona a los refranes; en vuelo, deriva y se mece.
- luces: la llama, las brasas o el brillo de la zona marcada; polillas alrededor de la primera llama.
- profundidad: 3 planos para el paneo con paralaje.

  python -m titeres.escenas_desde_cajas el_cuervo [--laminas i003 i004]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from rutas import DATOS  # noqa: E402
from titeres.escena import validar  # noqa: E402

REPO = AQUI.parent.parent


def px(caja, W, H):
    x0, y0, x1, y1 = caja[:4]
    return [int(round(x0 * W)), int(round(y0 * H)), int(round(x1 * W)), int(round(y1 * H))]


def contorno(gris: np.ndarray, caja) -> np.ndarray:
    """Máscara (bool, tamaño de la lámina) de la figura principal dentro de la caja."""
    from recortar_ia import birefnet
    H, W = gris.shape
    x0, y0, x1, y1 = caja
    mx, my = int(0.08 * (x1 - x0)), int(0.08 * (y1 - y0))
    ex0, ey0, ex1, ey1 = max(0, x0 - mx), max(0, y0 - my), min(W, x1 + mx), min(H, y1 + my)
    p = birefnet.mascara(gris[ey0:ey1, ex0:ex1])
    m = np.zeros((H, W), np.uint8)
    m[ey0:ey1, ex0:ex1] = (p > 0.5).astype(np.uint8)
    dentro = np.zeros_like(m); dentro[y0:y1, x0:x1] = 1
    m &= dentro
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n <= 1 or st[1:, cv2.CC_STAT_AREA].max() < 0.05 * (x1 - x0) * (y1 - y0):
        return None
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    m = (lab == k).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    return m.astype(bool)


def poligono(m: np.ndarray, detalle=0.004) -> list:
    cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    eps = detalle * (m.shape[0] + m.shape[1])
    a = cv2.approxPolyDP(c, eps, True)[:, 0, :]
    return [[int(x), int(y)] for x, y in a]


def abajo_centro(m):
    ys, xs = np.nonzero(m)
    return [int(xs.mean()), int(ys.max())]


def escena(libro: str, lam: str, an: dict, semilla: int) -> tuple[dict, list[str]]:
    jpg = DATOS / "libros" / libro / "fuente" / "ilustraciones" / f"{lam}.jpg"
    gris = cv2.imread(str(jpg), cv2.IMREAD_GRAYSCALE)
    H, W = gris.shape
    avisos = []
    d = {"_doc": f"Generada desde anotaciones_laminas.json con escenas_desde_cajas.py ({lam}).",
         "lamina": lam, "escala": 2, "semilla": semilla,
         "profundidad": {"planos": 3, "fuerza": 0.5}, "piezas": {}}
    hombre = contorno(gris, px(an["hombre"], W, H))
    if hombre is not None:
        cx0, cy0, cx1, cy1 = px(an["cabeza"], W, H)
        cab = np.zeros_like(hombre); cab[cy0:cy1, cx0:cx1] = True
        cab &= hombre
        cuello = cy1 - int(0.18 * (cy1 - cy0))
        cuerpo = hombre.copy(); cuerpo[cy0:cuello, cx0:cx1] = False
        # si el contorno quedó pegado a la caja (se llevó el sillón), respira menos: no se nota el borde recto
        hx0, hy0, hx1, hy1 = px(an["hombre"], W, H)
        borde = np.concatenate([cuerpo[hy0:hy1, hx0], cuerpo[hy0:hy1, hx1 - 1], cuerpo[hy0, hx0:hx1]]).mean()
        amp = 0.002 if borde > 0.3 else 0.005
        d["piezas"]["hombre"] = {"poligono": poligono(cuerpo), "pivote": abajo_centro(cuerpo), "z": 1,
                                 "mov": [{"tipo": "respirar", "amp": amp, "periodo": 4.2}]}
        if cab.sum() > 200:
            d["piezas"]["cabeza"] = {"poligono": poligono(cab, 0.0025), "pivote": [int((cx0 + cx1) / 2), cy1],
                                     "padre": "hombre", "hueco": True, "z": 2,
                                     "mov": [{"tipo": "cabeceo", "grados": 1.2, "vel": 0.9},
                                             {"tipo": "reaccion", "evento": "golpes", "grados": 3.0}]}
    else:
        avisos.append("hombre: BiRefNet no encontró la figura en la caja; sin títere")
    if "cuervo_umbral" in an:      # cuervo oscuro que BiRefNet no separa: caja + umbral de oscuridad
        x0, y0, x1, y1 = px(an["cuervo"], W, H)
        d["piezas"]["cuervo"] = {"caja": [x0, y0, x1, y1], "umbral": an["cuervo_umbral"], "hueco": True, "z": 3,
                                 "pivote": [int((x0 + x1) / 2), int((y0 + y1) / 2)],
                                 "mov": [{"tipo": "deriva", "px": [4, 3], "periodo": 2.2},
                                         {"tipo": "balanceo", "grados": 2.5, "periodo": 1.1}]}
    elif "cuervo" in an:
        cuervo = contorno(gris, px(an["cuervo"], W, H))
        if cuervo is None:
            avisos.append("cuervo: no se encontró en la caja; sin títere")
        else:
            ys, xs = np.nonzero(cuervo)
            if an.get("vuela"):
                piv = [int(xs.mean()), int(ys.mean())]
                mov = [{"tipo": "deriva", "px": [4, 3], "periodo": 2.2}, {"tipo": "balanceo", "grados": 2.5, "periodo": 1.1}]
            else:
                piv = abajo_centro(cuervo)
                mov = [{"tipo": "balanceo", "grados": 1.0, "periodo": 3.1}, {"tipo": "cabeceo", "grados": 1.5, "vel": 0.7},
                       {"tipo": "reaccion", "evento": "refranes", "grados": 4.0}]
            d["piezas"]["cuervo"] = {"poligono": poligono(cuervo, 0.003), "pivote": piv, "hueco": True, "z": 3, "mov": mov}
    luces, polilla = [], None
    for L in an.get("luces", []):
        x0, y0, x1, y1 = px(L, W, H); tipo = L[4]
        r = int(max(x1 - x0, y1 - y0) * (1.6 if tipo == "llama" else 0.8))
        luz = {"tipo": tipo, "zonas": [[x0, y0, x1, y1]], "halo": [int((x0 + x1) / 2), int((y0 + y1) / 2), r],
               "fuerza": {"llama": 0.18, "brasas": 0.2, "brillo": 0.08, "luna": 0.1}[tipo]}
        luces.append(luz)
        if tipo == "llama" and polilla is None:
            polilla = {"tipo": "polilla", "modo": "rondar", "centro": luz["halo"][:2],
                       "radio": [max(18, (x1 - x0)), max(14, (y1 - y0) // 2)], "tam": 5}
    if luces:
        d["luces"] = luces
    if polilla:
        d["voladores"] = [polilla]
    if not d["piezas"]:
        d.pop("piezas")
    return validar(d, f"{lam}.json"), avisos


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("libro"); ap.add_argument("--laminas", nargs="*")
    a = ap.parse_args(argv)
    anot = json.loads((REPO / "libros" / a.libro / "anotaciones_laminas.json").read_text(encoding="utf-8"))
    for lam, an in anot.items():
        if lam.startswith("_") or (a.laminas and lam not in a.laminas):
            continue
        d, avisos = escena(a.libro, lam, an, 100 + int(lam[1:]))
        (REPO / "libros" / a.libro / "escenas" / f"{lam}.json").write_text(
            json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(lam, sorted(d.get("piezas", {})), *avisos, flush=True)


if __name__ == "__main__":
    main()
