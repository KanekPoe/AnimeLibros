"""Planos de profundidad de una lámina, para el paneo con paralaje de animar.py.

Salida en datos/libros/<libro>/profundidad/<lámina>/:
  profundidad.png   profundidad relativa (16 bits, blanco = cerca), del tamaño de trabajo
  plano_1.png ...   pertenencia suave a cada plano más cercano que el fondo (8 bits)
  relleno.png       la lámina sin los planos cercanos (rellenada con LaMa, o TELEA si no
                    está), que es lo que se ve cuando un plano cercano se desplaza
  planos.json       número de planos, umbrales, tamaño y huellas

El tamaño de trabajo es el de animar.py: el de base.png de los títeres o el doble del jpg.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rutas import DATOS  # noqa: E402

from . import modelo  # noqa: E402

REPO = Path(__file__).resolve().parent.parent.parent


def umbrales(d: np.ndarray, n: int) -> list[float]:
    """Otsu de n clases sobre el histograma de la profundidad (64 niveles)."""
    h, b = np.histogram(d, bins=64, range=(0, 1))
    p = h / h.sum(); c = (b[:-1] + b[1:]) / 2
    def var_entre(cortes):
        lim = [0, *cortes, 64]; v = 0.0
        for a, z in zip(lim[:-1], lim[1:]):
            w = p[a:z].sum()
            if w > 0:
                mu = (p[a:z] * c[a:z]).sum() / w; v += w * mu * mu
        return v
    if n == 2:
        k = max(range(4, 60), key=lambda i: var_entre([i]))
        return [float(b[k])]
    mejor = max(((i, j) for i in range(4, 56) for j in range(i + 4, 60)), key=lambda ij: var_entre(list(ij)))
    return [float(b[mejor[0]]), float(b[mejor[1]])]


def etiquetas(d: np.ndarray, cortes: list[float]) -> np.ndarray:
    lab = np.zeros(d.shape, np.uint8)
    for c in cortes:
        lab += (d >= c).astype(np.uint8)
    k = max(3, int(d.shape[0] * 0.012) | 1)
    return cv2.medianBlur(lab, k)        # sin motas sueltas


def familias(dir_titeres: Path, H: int, W: int) -> list[np.ndarray]:
    """Una máscara por títere (pieza raíz + sus hijas), para que cada uno caiga entero en un plano."""
    j = dir_titeres / "manifiesto.json"
    if not j.exists():
        return []
    piezas = json.loads(j.read_text(encoding="utf-8"))["piezas"]
    def raiz(n):
        while piezas[n].get("padre"):
            n = piezas[n]["padre"]
        return n
    fam = {}
    for n, p in piezas.items():
        im = cv2.imread(str(dir_titeres / f"pieza_{n}.png"), cv2.IMREAD_UNCHANGED)
        if im is None or im.ndim < 3:
            continue
        x0, y0 = int(p["caja"][0]), int(p["caja"][1])
        a = im[..., 3] > 127
        # la caja puede salirse un poco de la lámina (margen de recorte): se recorta a la lámina
        ax0, ay0 = max(0, -x0), max(0, -y0)
        X0, Y0 = max(0, x0), max(0, y0)
        h, w = min(a.shape[0] - ay0, H - Y0), min(a.shape[1] - ax0, W - X0)
        m = fam.setdefault(raiz(n), np.zeros((H, W), bool))
        if h > 0 and w > 0:
            m[Y0:Y0 + h, X0:X0 + w] |= a[ay0:ay0 + h, ax0:ax0 + w]
    return list(fam.values())


def suave(lab: np.ndarray, k: int, sigma: float) -> np.ndarray:
    return cv2.GaussianBlur((lab == k).astype(np.float32), (0, 0), sigma)


def rellenar(gris: np.ndarray, hueco: np.ndarray) -> tuple[np.ndarray, str]:
    try:
        from recortar_ia import lama, modelos
        modelos.ruta("lama", descargar=False)
    except Exception:
        return cv2.inpaint(gris, hueco, 5, cv2.INPAINT_TELEA), "telea"
    res = gris
    n, comp = cv2.connectedComponents(hueco)
    for i in range(1, n):
        res = lama.rellenar(res, (comp == i).astype(np.uint8) * 255, contexto=0.5)
    return res, "lama"


def fuentes(dir_libro: Path, lam: str) -> tuple[np.ndarray, np.ndarray]:
    """(lámina completa, lámina sin títeres) en gris uint8, al tamaño de trabajo."""
    jpg = cv2.imread(str(dir_libro / "fuente/ilustraciones" / f"{lam}.jpg"), cv2.IMREAD_GRAYSCALE)
    if jpg is None:
        raise FileNotFoundError(dir_libro / "fuente/ilustraciones" / f"{lam}.jpg")
    base = cv2.imread(str(dir_libro / "titeres" / lam / "base.png"), cv2.IMREAD_GRAYSCALE)
    if base is None:
        base = cv2.resize(jpg, (jpg.shape[1] * 2, jpg.shape[0] * 2), interpolation=cv2.INTER_CUBIC)
    completa = cv2.resize(jpg, (base.shape[1], base.shape[0]), interpolation=cv2.INTER_CUBIC)
    return completa, base


def contenido(gris: np.ndarray) -> tuple[int, int, int, int]:
    """Caja del grabado sin el margen blanco del escaneo (misma regla que animar.py)."""
    def rango(perfil):
        idx = np.nonzero(perfil < 200)[0]
        n = len(perfil)
        if len(idx) == 0:
            return 0, n
        m = 0.025 * n
        return int(idx[0] + m), int(idx[-1] + 1 - m)
    x0, x1 = rango(gris.mean(axis=0)); y0, y1 = rango(gris.mean(axis=1))
    return x0, y0, x1, y1


def preparar(dir_libro: Path, lam: str, n: int = 3, salida: Path | None = None) -> dict:
    salida = Path(salida or dir_libro / "profundidad" / lam)
    salida.mkdir(parents=True, exist_ok=True)
    completa, base = fuentes(dir_libro, lam)
    H, W = completa.shape
    x0, y0, x1, y1 = contenido(completa)
    d = np.zeros((H, W), np.float32)              # el margen del papel cuenta como fondo
    d[y0:y1, x0:x1] = modelo.profundidad(completa[y0:y1, x0:x1])
    cortes = umbrales(d[y0:y1, x0:x1], n)
    lab = etiquetas(d, cortes)
    ancho_m = max(5, int(0.015 * H)) | 1
    for m in familias(dir_libro / "titeres" / lam, H, W):     # cada títere entero en su plano
        k = int(sum(np.median(d[m]) >= c for c in cortes))
        lab[cv2.dilate(m.astype(np.uint8), np.ones((ancho_m, ancho_m), np.uint8)) > 0] = k
    sigma = max(3.0, 0.012 * H)               # transición ancha: el piso en rampa no se corta
    cv2.imwrite(str(salida / "profundidad.png"), (d * 65535).astype(np.uint16))
    for k in range(1, n):
        cv2.imwrite(str(salida / f"plano_{k}.png"), (np.clip(suave(lab, k, sigma), 0, 1) * 255).astype(np.uint8))
    # hueco: todo lo que no es fondo, un poco ensanchado para que no quede el contorno
    cerca = (lab >= 1).astype(np.uint8) * 255
    r = max(3, int(0.008 * H))
    hueco = cv2.dilate(cerca, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
    relleno, metodo = rellenar(base, hueco)
    cv2.imwrite(str(salida / "relleno.png"), relleno)
    info = dict(lamina=lam, planos=n, umbrales=[round(c, 4) for c in cortes], ancho=W, alto=H,
                contenido=[x0, y0, x1, y1],
                fraccion=[round(float((lab[y0:y1, x0:x1] == k).mean()), 3) for k in range(n)], relleno=metodo,
                modelo=modelo.REPO_HF, revision=modelo.REVISION,
                huella_fuente=hashlib.sha256(completa.tobytes()).hexdigest()[:16])
    (salida / "planos.json").write_text(json.dumps(info, indent=1))
    return info


def pedido(libro: str, lam: str) -> dict | None:
    """El campo «profundidad» de la escena (en git), o None si la escena no lo pide."""
    p = REPO / "libros" / libro / "escenas" / f"{lam}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8")).get("profundidad")


def vigente(dir_libro: Path, lam: str, n: int) -> bool:
    """Al día si tiene ese número de planos y es más nuevo que la lámina y su base de títeres."""
    j = dir_libro / "profundidad" / lam / "planos.json"
    if not j.exists() or json.loads(j.read_text()).get("planos") != n:
        return False
    fuentes = [dir_libro / "fuente/ilustraciones" / f"{lam}.jpg", dir_libro / "titeres" / lam / "base.png"]
    return all(j.stat().st_mtime >= f.stat().st_mtime for f in fuentes if f.exists())


def libro(nombre: str, laminas=None, forzar=False, datos: Path | None = None) -> list[dict]:
    dir_libro = (datos or DATOS) / "libros" / nombre
    hechos = []
    for e in sorted((REPO / "libros" / nombre / "escenas").glob("*.json")):
        lam = e.stem
        if laminas and lam not in laminas:
            continue
        p = pedido(nombre, lam)
        if not p:
            continue
        n = p.get("planos", 3)
        if forzar or not vigente(dir_libro, lam, n):
            hechos.append(preparar(dir_libro, lam, n))
    return hechos
