"""Efectos de los títeres: una función pura por efecto, sin estado oculto.

Las fórmulas son las mismas que usaba escena_blender.py (para que el compositor y
Blender den el mismo movimiento); el azar sale siempre de una semilla, así que la
misma escena da exactamente el mismo resultado.

Coordenadas: píxeles de la lámina a escala (y hacia abajo). Los ángulos se dan como
en Blender: positivo = giro antihorario en pantalla.
"""
from __future__ import annotations

import math

import numpy as np


# ---------------- azar con semilla ----------------
def ruido(t: float, semilla: float, octavas: int = 3) -> float:
    """Ruido suave 1D (suma de senos con fases fijas): orgánico y sin loop visible. Rango ≈ ±1."""
    v, a, f = 0.0, 1.0, 1.0
    for o in range(octavas):
        ph = (semilla * 12.9898 + o * 78.233) % 6.283
        v += a * math.sin(t * f * 1.37 + ph) * math.cos(t * f * 0.61 + ph * 0.7)
        a *= 0.5; f *= 2.13
    return v / 1.75


class Azar:
    """Generador congruencial (el mismo de escena_blender.py): repetible en cualquier máquina."""
    def __init__(self, s: int):
        self.s = (s * 2654435761) & 0x7FFFFFFF or 1

    def __call__(self) -> float:
        self.s = (1103515245 * self.s + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF

    def entre(self, a: float, b: float) -> float:
        return a + (b - a) * self()


def suave(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


# ---------------- movimientos de pieza ----------------
def respirar(t: float, amp: float = 0.005, periodo: float = 4.5, fase: float = 0.0) -> float:
    """Factor de estiramiento vertical desde el pivote (1 = reposo)."""
    return 1.0 + amp * (0.5 - 0.5 * math.cos(2 * math.pi * t / periodo + fase))


def girar_cabeceo(t: float, grados: float = 1.0, vel: float = 1.0, fase: float = 0.0) -> float:
    return math.radians(grados) * ruido(t * vel, 5 + fase)


def girar_balanceo(t: float, grados: float = 1.0, periodo: float = 5.0, fase: float = 0.0) -> float:
    return math.radians(grados) * math.sin(2 * math.pi * t / periodo + fase) * (0.8 + 0.2 * ruido(t * 0.3, fase))


def girar_aleteo(t: float, grados: float = 10.0, hz: float = 2.0, fase: float = 0.0) -> float:
    return math.radians(grados) * math.sin(2 * math.pi * hz * t + fase)


def deriva(t: float, px=(3, 1), periodo: float = 12.0, fase: float = 0.0, escala: float = 1.0):
    """Desplazamiento lento (dx, dy) en px; dy positivo = hacia arriba, como en Blender."""
    dx = px[0] * escala * (math.sin(2 * math.pi * t / periodo + fase) * 0.7 + 0.3 * ruido(t * 0.2, fase))
    dy = px[1] * escala * (math.cos(2 * math.pi * t / periodo * 0.8 + fase) * 0.7 + 0.3 * ruido(t * 0.2, fase + 3))
    return dx, dy


def reaccion(t: float, eventos, grados: float, sube: float = 0.09, baja: float = 2.6, resto: float = 0.55) -> float:
    """Respuesta a eventos (golpes en la puerta): sube rápido y vuelve despacio a una fracción `resto`."""
    v = 0.0
    for i, e in enumerate(eventos):
        dt = t - e
        if dt <= 0:
            continue
        if i == 0 or eventos[i] - eventos[i - 1] > 1.5:
            v = max(v, (1 - math.exp(-dt / sube)) * (resto + (1 - resto) * math.exp(-max(dt - 0.5, 0) / baja)))
        else:
            v += 0.18 * math.exp(-dt / 0.12) * (1 - math.exp(-dt / 0.03))
    return math.radians(grados) * v


def mirar(t: float, intervalos, grados: float) -> float:
    """Gira hacia un lado durante cada intervalo (el cuervo al decir «¡Nunca más!») y vuelve."""
    v = 0.0
    for a, b in intervalos:
        v = max(v, suave((t - a + 0.25) / 0.35) * (1 - suave((t - b - 0.3) / 0.6)))
    return math.radians(grados) * v


def mov_pieza(mov, t: float, fase: float, escala: float, golpes, refranes):
    """Suma los movimientos de una pieza: (rot rad, estiramiento_y, dx px, dy px hacia arriba)."""
    rot, esc_y, dx, dy = 0.0, 1.0, 0.0, 0.0
    for j, m in enumerate(mov):
        tp = m["tipo"]; s = fase + j * 7.1
        if tp == "respirar":
            esc_y *= respirar(t, m.get("amp", 0.005), m.get("periodo", 4.5), s)
        elif tp == "cabeceo":
            rot += girar_cabeceo(t, m.get("grados", 1.0), m.get("vel", 1.0), s)
        elif tp == "balanceo":
            rot += girar_balanceo(t, m.get("grados", 1.0), m.get("periodo", 5.0), s)
        elif tp == "aleteo":
            rot += girar_aleteo(t, m.get("grados", 10), m.get("hz", 2.0), s)
        elif tp == "deriva":
            ddx, ddy = deriva(t, m.get("px", [3, 1]), m.get("periodo", 12.0), s, escala)
            dx += ddx; dy += ddy
        elif tp == "reaccion":
            ev = golpes if m.get("evento", "golpes") == "golpes" else [r[0] for r in refranes]
            rot += reaccion(t, ev, m.get("grados", 4.0), baja=m.get("baja", 2.6), resto=m.get("resto", 0.55))
        elif tp == "mirar":
            rot += mirar(t, refranes if m.get("evento", "refranes") == "refranes" else [], m.get("grados", 8.0))
    return rot, esc_y, dx, dy


# ---------------- parpadeo ----------------
def tiempos_parpadeo(azar: Azar, intervalo, extra, t_fin: float):
    """Instantes de parpadeo: intervalos al azar (con semilla) y algún doble parpadeo."""
    ts, t = list(extra), azar.entre(0.3, intervalo[1])
    while t < t_fin:
        ts.append(t); t += azar.entre(*intervalo)
        if azar() < 0.18:
            ts.append(t - 0.32)
    return sorted(ts)


def parpadeo(t: float, ts, dura: float = 0.14) -> float:
    """Cierre del párpado 0..1: baja rápido (40 %) y sube más despacio."""
    v = 0.0
    for s in ts:
        d = t - s
        if 0 <= d < dura * 0.4:
            v = max(v, d / (dura * 0.4))
        elif dura * 0.4 <= d < dura:
            v = max(v, 1 - (d - dura * 0.4) / (dura * 0.6))
    return v


# ---------------- boca ----------------
def boca(env: dict, cuadro: int, abre_px: float, grados: float):
    """Apertura de la mandíbula en un cuadro: (dy px hacia abajo, giro rad horario)."""
    v = env.get(str(cuadro), 0.0)
    return abre_px * v, math.radians(grados) * v


# ---------------- temblor de luz ----------------
def temblor_luz(tipo: str, t: float, s: float) -> float:
    """Intensidad relativa de una luz (multiplica a `fuerza`)."""
    if tipo == "llama":
        return 0.5 + 0.22 * ruido(t * 1.3, 11 + s) + 0.12 * ruido(t * 7.0, 23 + s) + 0.06 * math.sin(t * 31.0 + s)
    if tipo == "brasas":
        return 0.55 + 0.3 * ruido(t * 0.45, 13 + s) + 0.12 * max(0, ruido(t * 3.1, 29 + s))
    if tipo == "luna":
        return 0.75 + 0.2 * ruido(t * 0.12, 17 + s)
    return 0.5 + 0.3 * ruido(t * 0.3, s)        # "brillo": resplandor sobrenatural, lento


# ---------------- voladores (aves, murciélagos, polillas) ----------------
def plan_cruces(v: dict, t0: float, t1: float, semilla: int, idx: int, escala: float):
    """Cruces de un volador por su zona: lista de (inicio, duración, sentido, altura, curva)."""
    r = Azar(semilla * 31 + idx); cs = []
    t = t0 + r.entre(0.5, v.get("cada", [6, 12])[0])
    x0, y0, x1, y1 = v["zona"]
    while t < t1:
        dur = (x1 - x0) / (v.get("vel", 60) * escala) * r.entre(0.8, 1.25)
        cs.append((t, dur, 1 if r() < 0.5 else -1, r.entre(0.15, 0.85), r.entre(-0.15, 0.15)))
        t += dur + r.entre(*v.get("cada", [6, 12]))
    return cs


def volador(v: dict, t: float, i: int, cruces):
    """Estado de un volador: (x, y, escala_x, escala_y, rot rad, visible)."""
    fl = abs(math.sin(t * 2 * math.pi * v.get("aleteo_hz", 9.7) + i))
    if v.get("modo") == "rondar":
        cx, cy = v["centro"]; rx, ry = v["radio"]
        x = cx + rx * ruido(t * 0.9, 31 + i) * 1.3 + rx * 0.35 * math.sin(t * 5.1 + i)
        y = cy + ry * ruido(t * 0.8, 47 + i) * 1.3 + ry * 0.3 * math.sin(t * 6.3 + 1 + i)
        vis = True
    else:
        x0, y0, x1, y1 = v["zona"]; x, y, vis = -9999.0, -9999.0, False
        for (ts, dur, sen, alt, cur) in cruces:
            u = (t - ts) / dur
            if 0 <= u <= 1:
                uu = u if sen > 0 else 1 - u
                x = x0 + (x1 - x0) * uu
                y = y0 + (y1 - y0) * (alt + cur * math.sin(math.pi * u) + 0.03 * math.sin(t * 3.3))
                vis = True
    sx = 0.25 + 0.75 * fl
    sy = 1.0 if v["tipo"] == "polilla" else 0.6 + 0.4 * fl
    rot = 0.5 * ruido(t * 2, 59 + i) if v["tipo"] == "polilla" else 0.08 * ruido(t, 61 + i)
    return x, y, sx, sy, rot, vis


# ---------------- geometría ----------------
def afin(pivote, rot: float = 0.0, esc_y: float = 1.0, dx: float = 0.0, dy_arriba: float = 0.0, esc_x: float = 1.0):
    """Matriz 3x3 (coordenadas de imagen) de: estirar y girar alrededor del pivote y luego desplazar.

    Equivale a la pose de un hueso de Blender con la cabeza en el pivote."""
    hx, hy = pivote
    c, s = math.cos(rot), math.sin(rot)
    # giro antihorario en pantalla con y hacia abajo: [[c, s], [-s, c]]
    a = np.array([[c * esc_x, s * esc_y, 0.0], [-s * esc_x, c * esc_y, 0.0], [0.0, 0.0, 1.0]])
    m = np.array([[1.0, 0, hx + dx], [0, 1.0, hy - dy_arriba], [0, 0, 1.0]]) @ a @ np.array([[1.0, 0, -hx], [0, 1.0, -hy], [0, 0, 1.0]])
    return m


def campo_malla(xx, yy, w, h, piv):
    """Respirar con malla suave: desplazamiento (fx, fy) de cada punto por unidad de estiramiento.

    El pecho (centro de la pieza, entre el pivote y los hombros) sube y se ensancha más
    que los bordes, y el pivote queda fijo; con cv2.remap se aplica a la textura. Es la
    misma subida que la escala de Blender en el centro, pero sin estirar la pieza entera
    como un bloque. Coordenadas de imagen (fy < 0 = hacia arriba)."""
    px, py = piv
    u = (xx - w / 2) / max(w / 2, 1)
    wx = 0.35 + 0.65 * np.exp(-2.2 * u * u)                       # 1 en el centro, ~0.4 en los bordes
    vv = np.clip((py - yy) / max(py, 1.0), 0, 1)
    wy = np.sin(np.pi * 0.9 * vv) ** 0.8                           # 0 en el pivote, máximo a media altura
    fxm = 0.35 * (xx - px) * wy
    fym = -(py - yy) * wx
    return np.asarray(fxm, np.float32), np.asarray(fym, np.float32)
