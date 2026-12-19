"""Capas de una lámina: fondo fijo y piezas RGBA con pivote y orden.

Lee lo que ya produce recortar.py en datos/.../titeres/<lámina>/ (base.png, pieza_*.png,
parpado_*.png, luz_*.png, volador_*.png y manifiesto.json).

Todo se compone en luz lineal y en gris (como lo hacía Blender con emisión pura y la
transformación «Standard»), con alfa premultiplicado y la máscara erosionada 1 píxel
para que las piezas no dejen halo al moverse.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

# ---------------- sRGB <-> lineal ----------------
_s = np.arange(256, dtype=np.float64) / 255
A_LINEAL = np.where(_s <= 0.04045, _s / 12.92, ((_s + 0.055) / 1.055) ** 2.4).astype(np.float32)
_NIV = 4096
_l = np.arange(_NIV, dtype=np.float64) / (_NIV - 1)
A_SRGB = np.clip(np.round(255 * np.where(_l <= 0.0031308, _l * 12.92, 1.055 * _l ** (1 / 2.4) - 0.055)), 0, 255).astype(np.uint8)


def a_lineal(gris_u8: np.ndarray) -> np.ndarray:
    return A_LINEAL[gris_u8]


def a_srgb(lineal: np.ndarray) -> np.ndarray:
    idx = np.clip(lineal * (_NIV - 1) + 0.5, 0, _NIV - 1).astype(np.int32)
    return A_SRGB[idx]


def leer_rgba(ruta: Path, erosion: int = 1):
    """Devuelve (premultiplicado lineal, alfa) como un arreglo float32 de 2 canales (h, w, 2)."""
    im = cv2.imread(str(ruta), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise FileNotFoundError(ruta)
    if im.ndim == 2:
        gris, alfa = im, np.full(im.shape, 255, np.uint8)
    else:
        gris = im[..., 0] if im.shape[2] < 3 else cv2.cvtColor(im[..., :3], cv2.COLOR_BGR2GRAY)
        alfa = im[..., 3] if im.shape[2] == 4 else np.full(gris.shape, 255, np.uint8)
    if erosion:
        alfa = cv2.erode(alfa, np.ones((2 * erosion + 1, 2 * erosion + 1), np.uint8))
    a = alfa.astype(np.float32) / 255
    return np.dstack([a_lineal(gris) * a, a]).astype(np.float32)


@dataclass
class Pieza:
    nombre: str
    tex: np.ndarray            # (h, w, 2): gris lineal premultiplicado y alfa
    caja: tuple                # x0, y0, x1, y1 en la lámina (px a escala)
    pivote: tuple
    padre: str | None
    z: float
    mov: list
    malla: bool = False        # respirar con malla suave (cv2.remap)


@dataclass
class Parpado:
    nombre: str
    tex: np.ndarray
    caja: tuple
    pieza: str
    intervalo: tuple
    z: float


@dataclass
class Luz:
    alfa: np.ndarray           # (h, w) float32: cuánto suma la luz en cada píxel
    caja: tuple
    tipo: str
    fuerza: float


@dataclass
class Volador:
    tex: np.ndarray
    datos: dict


@dataclass
class Capas:
    dir: Path
    man: dict
    base: np.ndarray           # gris uint8 (H, W)
    piezas: dict = field(default_factory=dict)
    parpados: dict = field(default_factory=dict)
    luces: list = field(default_factory=list)
    voladores: list = field(default_factory=list)

    @property
    def ancho(self): return self.man["ancho"]

    @property
    def alto(self): return self.man["alto"]

    def orden(self):
        """Piezas y párpados de atrás hacia adelante (párpado = z de su pieza + 0.5)."""
        items = [(p.z, 0, i, p) for i, p in enumerate(self.piezas.values())]
        items += [(q.z, 1, i, q) for i, q in enumerate(self.parpados.values())]
        return [x[-1] for x in sorted(items, key=lambda x: (x[0], x[1], x[2]))]

    def recuadro(self):
        """Rectángulo que contiene todo lo que se mueve (igual que el render border de Blender)."""
        K = self.man["escala"]; cajas = []; mg = 10 * K
        for p in self.man["piezas"].values():
            x0, y0, x1, y1 = p["caja"]; cajas.append((x0 - mg, y0 - mg, x1 + mg, y1 + mg))
        for p in self.man["parpados"].values(): cajas.append(tuple(p["caja"]))
        for L in self.man["luces"]: cajas.append(tuple(L["caja"]))
        for v in self.man["voladores"]:
            t4 = v["tam"] * 3
            if v.get("modo") == "rondar":
                cx, cy = v["centro"]; rx, ry = v["radio"]
                cajas.append((cx - 2 * rx - t4, cy - 2 * ry - t4, cx + 2 * rx + t4, cy + 2 * ry + t4))
            else:
                x0, y0, x1, y1 = v["zona"]; cajas.append((x0 - t4, y0 - t4, x1 + t4, y1 + t4))
        if not cajas:
            return (0, 0, 2, 2)
        W, H = self.ancho, self.alto
        bx0 = max(0, int(min(c[0] for c in cajas))); by0 = max(0, int(min(c[1] for c in cajas)))
        bx1 = min(W, int(max(c[2] for c in cajas))); by1 = min(H, int(max(c[3] for c in cajas)))
        return (bx0, by0, bx1, by1)


def cargar(dir_titeres: Path, man: dict, escena: dict | None = None, erosion: int = 1) -> Capas:
    d = Path(dir_titeres)
    base = cv2.imread(str(d / "base.png"), cv2.IMREAD_GRAYSCALE)
    if base is None:
        raise FileNotFoundError(d / "base.png")
    c = Capas(d, man, base)
    for n, p in man["piezas"].items():
        malla = any(m["tipo"] == "respirar" and m.get("malla", True) for m in p["mov"])
        c.piezas[n] = Pieza(n, leer_rgba(d / f"pieza_{n}.png", erosion), tuple(p["caja"]), tuple(p["pivote"]),
                            p["padre"], p["z"], p["mov"], malla)
    for n, p in man["parpados"].items():
        z = man["piezas"][p["pieza"]]["z"] + 0.5 if p["pieza"] in man["piezas"] else 0.5
        c.parpados[n] = Parpado(n, leer_rgba(d / f"parpado_{n}.png", 0), tuple(p["caja"]), p["pieza"],
                                tuple(p["intervalo"]), z)
    for i, L in enumerate(man["luces"]):
        im = cv2.imread(str(d / f"luz_{i}.png"), cv2.IMREAD_UNCHANGED)
        c.luces.append(Luz(im[..., 3].astype(np.float32) / 255, tuple(L["caja"]), L["tipo"], L["fuerza"]))
    for v in man["voladores"]:
        c.voladores.append(Volador(leer_rgba(d / f"volador_{v['tipo']}.png", 0), v))
    return c
