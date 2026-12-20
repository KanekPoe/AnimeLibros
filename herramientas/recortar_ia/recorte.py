"""Recorta las piezas de una escena con IA y rellena el fondo que dejan.

Parte del recorte de siempre (recortar.py: polígono o umbral, párpados, luces, voladores,
manifiesto) y por cada pieza:
  1. máscara por texto con SAM 3 (campo opcional `prompt_recorte`), si el modelo está;
  2. si no, BiRefNet sobre un recorte alrededor de la pieza, limitado a una franja cerca
     del polígono (para que no se lleve otra figura);
  3. si la máscara de IA no se parece a la pieza (área o solapamiento fuera de rango), se
     queda la del polígono: recortar.py es el respaldo.
Después rellena con LaMa solo el hueco de las piezas con hueco=true, con una máscara
apenas más grande que la pieza, y guarda piezas, mascaras/ y fondo_limpio.png.

Caché: las máscaras y el relleno se guardan por huella (imagen + definición de la pieza +
texto + versión), así que recortar otra vez la misma lámina no vuelve a correr los modelos.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter

from . import modelos

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from titeres import escena as escena_mod  # noqa: E402

VERSION = "1"
LLAMADAS = {"birefnet": 0, "lama": 0}      # para comprobar la caché en las pruebas


def huella(*partes) -> str:
    h = hashlib.sha256()
    for p in partes:
        h.update(p if isinstance(p, bytes) else json.dumps(p, sort_keys=True, ensure_ascii=False).encode())
    return h.hexdigest()[:24]


def _cache(dir_cache: Path, clave: str, calcular):
    p = dir_cache / f"{clave}.png"
    if p.exists():
        return cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
    im = calcular()
    dir_cache.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(p), im)
    return im


def lamina_escalada(jpg: Path, k: int) -> np.ndarray:
    """La misma lámina a escala que usa recortar.py (Lanczos + enfoque suave)."""
    src = Image.open(jpg).convert("L")
    im = src.resize((src.width * k, src.height * k), Image.LANCZOS)
    return np.asarray(im.filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=2)))


def mascara_ia(arr: np.ndarray, guia: np.ndarray, k: int):
    """Máscara de BiRefNet limitada a la zona de la pieza. Devuelve (alfa uint8, info)."""
    ys, xs = np.nonzero(guia > 127)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    mw, mh = int((x1 - x0) * 0.25) + 4 * k, int((y1 - y0) * 0.25) + 4 * k
    H, W = arr.shape
    cx0, cy0, cx1, cy1 = max(0, x0 - mw), max(0, y0 - mh), min(W, x1 + mw), min(H, y1 + mh)
    LLAMADAS["birefnet"] += 1
    from . import birefnet
    p = birefnet.mascara(arr[cy0:cy1, cx0:cx1])
    full = np.zeros(arr.shape, np.float32); full[cy0:cy1, cx0:cx1] = p
    # franja permitida: el polígono crecido un 8 % de su tamaño (la IA afina el borde, no inventa)
    r = max(3 * k, int(0.08 * max(x1 - x0, y1 - y0)))
    zona = cv2.GaussianBlur(cv2.dilate((guia > 127).astype(np.uint8), np.ones((2 * r + 1, 2 * r + 1), np.uint8)).astype(np.float32),
                            (0, 0), r / 3)
    alfa = np.clip((full - 0.35) / 0.3, 0, 1) * zona
    alfa = cv2.GaussianBlur(alfa, (0, 0), 0.6 * k)
    a_ia, a_g = (alfa > 0.5), (guia > 127)
    inter, union = (a_ia & a_g).sum(), (a_ia | a_g).sum()
    info = dict(area_relativa=round(float(a_ia.sum()) / max(a_g.sum(), 1), 2), iou=round(float(inter) / max(union, 1), 2))
    return (alfa * 255).astype(np.uint8), info


def recortar(ruta_escena, salida: Path | None = None, dir_cache: Path | None = None, forzar_base: bool = False) -> dict:
    esc = escena_mod.cargar(ruta_escena)
    esc.recortar(forzar=forzar_base)                 # recorte de siempre: base, párpados, luces…
    src_dir = esc.dir_titeres
    out = Path(salida) if salida else src_dir.parent.parent / "titeres_ia" / esc.lamina
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(src_dir, out, ignore=shutil.ignore_patterns("render*", "*.blend*"))
    dir_cache = Path(dir_cache) if dir_cache else escena_mod.DATOS / "cache" / "recortar_ia"
    man = json.loads((out / "manifiesto.json").read_text(encoding="utf-8"))
    k = man["escala"]
    jpg = esc.dir_libro / "fuente" / "ilustraciones" / f"{esc.lamina}.jpg"
    arr = lamina_escalada(jpg, k)
    H, W = arr.shape
    hj = jpg.read_bytes()
    (out / "mascaras").mkdir(exist_ok=True)
    informe = dict(lamina=esc.lamina, sam3=modelos.sam3_disponible(), piezas={})
    alfas = {}
    for n, p in esc.datos.get("piezas", {}).items():
        mp = man["piezas"][n]
        x0, y0, x1, y1 = mp["caja"]
        pz = cv2.imread(str(src_dir / f"pieza_{n}.png"), cv2.IMREAD_UNCHANGED)
        guia = np.zeros((H, W), np.uint8)
        gx0, gy0 = max(x0, 0), max(y0, 0); gx1, gy1 = min(x1, W), min(y1, H)
        guia[gy0:gy1, gx0:gx1] = pz[gy0 - y0:gy1 - y0, gx0 - x0:gx1 - x0, 3]
        metodo, motivo = "poligono", None
        if p.get("hueco") == "boca":
            alfa, info = guia, {}
            motivo = "mandíbula: se queda el polígono (pieza muy pequeña)"
        else:
            prompt = p.get("prompt_recorte", "")
            if prompt and informe["sam3"]:
                motivo = "SAM 3 está en disco pero aún no está conectado; se usa BiRefNet"
            clave = huella(VERSION, "birefnet", hj, p, k)
            info = {}

            def calc():
                a, inf = mascara_ia(arr, guia, k)
                info.update(inf)
                return a
            alfa = _cache(dir_cache, clave, calc)
            if not info:
                a_ia, a_g = alfa > 127, guia > 127
                info = dict(area_relativa=round(float(a_ia.sum()) / max(a_g.sum(), 1), 2),
                            iou=round(float((a_ia & a_g).sum()) / max((a_ia | a_g).sum(), 1), 2))
            if 0.55 <= info["area_relativa"] <= 1.6 and info["iou"] >= 0.5:
                metodo = "birefnet"
            else:
                alfa = guia
                motivo = (motivo + "; " if motivo else "") + \
                    f"la máscara de IA no se parece a la pieza (área {info['area_relativa']}, solape {info['iou']}): se usa el polígono"
        alfas[n] = alfa
        informe["piezas"][n] = dict(metodo=metodo, motivo=motivo, **info)
        # pieza nueva: gris de la pieza original (que trae pintada la boca si tiene mandíbula) sobre la lámina
        gris = arr.copy()
        gris[gy0:gy1, gx0:gx1] = pz[gy0 - y0:gy1 - y0, gx0 - x0:gx1 - x0, 0]
        ys, xs = np.nonzero(alfa > 8)
        c = [int(xs.min()) - 3, int(ys.min()) - 3, int(xs.max()) + 4, int(ys.max()) + 4]
        c = [max(c[0], 0), max(c[1], 0), min(c[2], W), min(c[3], H)]
        sub_g, sub_a = gris[c[1]:c[3], c[0]:c[2]], alfa[c[1]:c[3], c[0]:c[2]]
        cv2.imwrite(str(out / f"pieza_{n}.png"), np.dstack([sub_g, sub_g, sub_g, sub_a]))
        cv2.imwrite(str(out / "mascaras" / f"{n}.png"), sub_a)
        mp["caja"] = c
    # fondo limpio: LaMa solo en el hueco de las piezas con hueco=true, un poco más grande
    hueco = np.zeros((H, W), np.uint8)
    for n, p in esc.datos.get("piezas", {}).items():
        if p.get("hueco") is True:
            hueco |= cv2.dilate((alfas[n] > 20).astype(np.uint8) * 255, np.ones((4 * k + 1, 4 * k + 1), np.uint8))
    if hueco.any():
        from . import lama

        def calc_fondo():
            res = arr.copy()
            n_c, lab = cv2.connectedComponents((hueco > 0).astype(np.uint8))
            for i in range(1, n_c):
                LLAMADAS["lama"] += 1
                res = lama.rellenar(res, ((lab == i) * 255).astype(np.uint8))
            return res
        fondo = _cache(dir_cache, huella(VERSION, "lama", hj, hueco.tobytes()), calc_fondo)
        informe["fondo"] = "lama"
    else:
        fondo = cv2.imread(str(src_dir / "base.png"), cv2.IMREAD_GRAYSCALE)
        informe["fondo"] = "sin huecos"
    cv2.imwrite(str(out / "fondo_limpio.png"), fondo)
    cv2.imwrite(str(out / "base.png"), fondo)
    (out / "manifiesto.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "recorte_ia.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    informe["dir"] = str(out)
    return informe


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="python -m recortar_ia", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("escenas", nargs="+")
    ap.add_argument("--salida", help="carpeta de salida (por defecto titeres_ia/<lámina>)")
    a = ap.parse_args(argv)
    for e in a.escenas:
        inf = recortar(e, Path(a.salida) / Path(e).stem if a.salida else None)
        print(json.dumps(inf, ensure_ascii=False))


if __name__ == "__main__":
    main()
