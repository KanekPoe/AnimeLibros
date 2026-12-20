"""Planos de profundidad (modelo simulado) y el campo «profundidad» de la escena."""
import json

import cv2
import numpy as np
import pytest

from profundidad import planos
from titeres.escena import EscenaInvalida, validar


@pytest.fixture
def libro(tmp_path, monkeypatch):
    d = tmp_path / "libros" / "prueba"
    (d / "fuente/ilustraciones").mkdir(parents=True)
    g = np.full((200, 140), 230, np.uint8)
    g[10:190, 10:130] = 90                          # grabado con margen blanco
    cv2.imwrite(str(d / "fuente/ilustraciones/i001.jpg"), g)
    # títere: una pieza que cruza el corte de profundidad, con una hija
    t = d / "titeres/i001"; t.mkdir(parents=True)
    cv2.imwrite(str(t / "base.png"), np.full((400, 280), 90, np.uint8))
    pz = np.zeros((120, 60, 4), np.uint8); pz[..., 3] = 255
    cv2.imwrite(str(t / "pieza_cuerpo.png"), pz)
    cv2.imwrite(str(t / "pieza_cabeza.png"), pz[:30, :30])
    (t / "manifiesto.json").write_text(json.dumps({"piezas": {
        "cuerpo": {"caja": [100, 140, 160, 260], "padre": None},
        "cabeza": {"caja": [115, 110, 145, 140], "padre": "cuerpo"}}}))
    # profundidad simulada: rampa de arriba (lejos) a abajo (cerca)
    monkeypatch.setattr(planos.modelo, "profundidad",
                        lambda gris: np.repeat(np.linspace(0, 1, gris.shape[0], dtype=np.float32)[:, None], gris.shape[1], 1))
    monkeypatch.setattr(planos, "rellenar", lambda gris, hueco: (cv2.inpaint(gris, hueco, 3, cv2.INPAINT_TELEA), "telea"))
    return d


@pytest.mark.parametrize("n", [2, 3])
def test_preparar(libro, n):
    info = planos.preparar(libro, "i001", n)
    sal = libro / "profundidad/i001"
    assert info["planos"] == n and len(info["umbrales"]) == n - 1
    assert sorted(info["umbrales"]) == info["umbrales"]
    assert abs(sum(info["fraccion"]) - 1) < 0.01 and min(info["fraccion"]) > 0.05
    for k in range(1, n):
        m = cv2.imread(str(sal / f"plano_{k}.png"), 0)
        assert m.shape == (400, 280) and m.max() > 200
    assert cv2.imread(str(sal / "relleno.png"), 0).shape == (400, 280)
    assert json.loads((sal / "planos.json").read_text())["planos"] == n


def test_margen_es_fondo(libro):
    planos.preparar(libro, "i001", 2)
    m = cv2.imread(str(libro / "profundidad/i001/plano_1.png"), 0)
    assert m[-3:, :].max() < 30                   # el papel de abajo no es «cerca» aunque la rampa lo diga


def test_titere_entero_en_un_plano(libro):
    planos.preparar(libro, "i001", 2)
    m = cv2.imread(str(libro / "profundidad/i001/plano_1.png"), 0)
    cuerpo = m[150:250, 110:150]; cabeza = m[115:135, 120:140]
    vals = np.concatenate([cuerpo.ravel(), cabeza.ravel()])
    assert vals.min() > 200 or vals.max() < 55     # todo el títere (con su hija) del mismo lado


def test_umbrales_otsu():
    d = np.concatenate([np.full(1000, 0.1), np.full(1000, 0.5), np.full(1000, 0.9)]).astype(np.float32)
    a, b = planos.umbrales(d, 3)
    assert 0.1 < a < 0.5 < b < 0.9


def test_esquema_profundidad():
    validar({"lamina": "i001", "profundidad": {"planos": 3, "fuerza": 0.5}})
    validar({"lamina": "i001", "profundidad": {}})
    for malo in ({"planos": 4}, {"fuerza": 2}, {"capas": 2}):
        with pytest.raises(EscenaInvalida):
            validar({"lamina": "i001", "profundidad": malo})
