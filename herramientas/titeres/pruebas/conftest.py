"""Escena sintética pequeña (sin depender de datos/): fondo, dos piezas con jerarquía,
un párpado, una luz y un volador. Sirve para las pruebas de render y el cuadro de referencia."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # herramientas/


def _rgba(gris, alfa):
    return np.dstack([gris, gris, gris, alfa]).astype(np.uint8)


def hacer_escena(d: Path) -> dict:
    d.mkdir(parents=True, exist_ok=True)
    W, H = 240, 180
    yy, xx = np.mgrid[0:H, 0:W]
    base = (150 + 60 * np.sin(xx / 9.0) * np.cos(yy / 7.0)).astype(np.uint8)   # «grabado» con rayado
    cv2.imwrite(str(d / "base.png"), base)
    # torso: elipse oscura con rayas; cabeza: círculo hijo del torso
    t = np.zeros((70, 50), np.uint8); cv2.ellipse(t, (25, 35), (22, 33), 0, 0, 360, 255, -1)
    tg = (60 + 30 * (np.arange(50)[None, :] % 4 < 2)).astype(np.uint8).repeat(70, 0)
    cv2.imwrite(str(d / "pieza_torso.png"), _rgba(tg, cv2.GaussianBlur(t, (0, 0), 1.0)))
    c = np.zeros((30, 30), np.uint8); cv2.circle(c, (15, 15), 13, 255, -1)
    cv2.imwrite(str(d / "pieza_cabeza.png"), _rgba(np.full((30, 30), 90, np.uint8), cv2.GaussianBlur(c, (0, 0), 0.8)))
    e = np.zeros((6, 10), np.uint8); cv2.ellipse(e, (5, 3), (4, 2), 0, 0, 360, 255, -1)
    cv2.imwrite(str(d / "parpado_ojo.png"), _rgba(np.full((6, 10), 120, np.uint8), e))
    luz = np.zeros((40, 40), np.uint8); cv2.circle(luz, (20, 20), 16, 255, -1)
    cv2.imwrite(str(d / "luz_0.png"), _rgba(np.full((40, 40), 255, np.uint8), cv2.GaussianBlur(luz, (0, 0), 5)))
    v = np.zeros((24, 24), np.uint8); cv2.fillPoly(v, [np.array([[2, 8], [12, 14], [22, 8], [12, 18]])], 255)
    cv2.imwrite(str(d / "volador_ave.png"), _rgba(np.full((24, 24), 30, np.uint8), v))
    man = dict(lamina="prueba", escala=2, ancho=W, alto=H, fps=24, tramos=[[1.0, 3.0]], semilla=5,
               piezas=dict(
                   torso=dict(caja=[60, 90, 110, 160], pivote=[85, 160], padre=None, z=1,
                              mov=[dict(tipo="respirar", amp=0.03, periodo=2.0)]),
                   cabeza=dict(caja=[70, 62, 100, 92], pivote=[85, 92], padre="torso", z=2,
                               mov=[dict(tipo="cabeceo", grados=6, vel=2.0), dict(tipo="reaccion", evento="golpes", grados=10)])),
               parpados=dict(ojo=dict(caja=[80, 70, 90, 76], pieza="cabeza", intervalo=[0.4, 0.8])),
               bocas={}, luces=[dict(caja=[150, 30, 190, 70], tipo="llama", fuerza=0.4)],
               voladores=[dict(tipo="ave", modo="rondar", centro=[200, 120], radio=[15, 10], tam=6)],
               golpes=[1.5, 1.82, 2.12], refranes=[])
    (d / "manifiesto.json").write_text(json.dumps(man))
    return man


@pytest.fixture
def escena_sintetica(tmp_path):
    d = tmp_path / "prueba"
    return d, hacer_escena(d)
