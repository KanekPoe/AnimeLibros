import math

import numpy as np
import pytest

from titeres import efectos as fx

T = np.linspace(0, 30, 721)


def test_azar_repetible():
    a, b = fx.Azar(7), fx.Azar(7)
    assert [a() for _ in range(50)] == [b() for _ in range(50)]
    assert [fx.Azar(7)() for _ in range(3)] != [fx.Azar(8)() for _ in range(3)]
    assert all(0 <= x <= 1 for x in (fx.Azar(3)() for _ in range(100)))


def test_ruido_suave_y_acotado():
    v = np.array([fx.ruido(t, 3) for t in T])
    assert np.abs(v).max() <= 1.0
    assert np.abs(np.diff(v)).max() < 0.1          # sin saltos entre cuadros
    assert v.std() > 0.1


def test_respirar():
    v = np.array([fx.respirar(t, 0.02, 4.0, 0.3) for t in T])
    assert v.min() >= 1.0 - 1e-9 and v.max() <= 1.02 + 1e-9
    assert fx.respirar(0.0, 0.02, 4.0) == pytest.approx(fx.respirar(4.0, 0.02, 4.0))   # periódico


@pytest.mark.parametrize("f, kw", [
    (fx.girar_cabeceo, dict(grados=2.0, vel=1.0)),
    (fx.girar_balanceo, dict(grados=2.0, periodo=3.0)),
    (fx.girar_aleteo, dict(grados=2.0, hz=1.0)),
])
def test_girar_acotado(f, kw):
    v = np.array([f(t, fase=1.0, **kw) for t in T])
    assert np.abs(v).max() <= math.radians(2.0) * 1.01
    assert np.abs(v).max() > math.radians(0.5)


def test_deriva():
    d = np.array([fx.deriva(t, (3, 1), 12.0, 0.5, escala=2) for t in T])
    assert np.abs(d[:, 0]).max() <= 6.01 and np.abs(d[:, 1]).max() <= 2.01


def test_reaccion_a_golpes():
    ev = [10.0, 10.32, 10.62]
    assert fx.reaccion(9.9, ev, 4) == 0
    pico = max(fx.reaccion(t, ev, 4) for t in np.arange(10, 11, 0.01))
    assert math.radians(3) < pico < math.radians(5)
    assert fx.reaccion(30, ev, 4) == pytest.approx(math.radians(4) * 0.55, rel=0.02)   # se queda en `resto`


def test_mirar():
    assert fx.mirar(0, [[5, 6]], 8) == 0
    assert fx.mirar(5.6, [[5, 6]], 8) == pytest.approx(math.radians(8))
    assert fx.mirar(9, [[5, 6]], 8) == 0


def test_parpadeo():
    ts = fx.tiempos_parpadeo(fx.Azar(3), (2.2, 5.0), [], 60)
    assert ts == fx.tiempos_parpadeo(fx.Azar(3), (2.2, 5.0), [], 60)
    assert 10 <= len(ts) <= 30
    v = [fx.parpadeo(t, [1.0]) for t in np.arange(0.9, 1.3, 0.001)]
    assert max(v) == pytest.approx(1.0, abs=0.02) and min(v) == 0
    assert fx.parpadeo(1.0 + 0.14, [1.0]) == 0      # dura 0.14 s


def test_boca():
    dy, rot = fx.boca({"10": 0.5}, 10, 4.0, 3)
    assert dy == 2.0 and rot == pytest.approx(math.radians(1.5))
    assert fx.boca({"10": 0.5}, 11, 4.0, 3) == (0.0, 0.0)


@pytest.mark.parametrize("tipo, lo, hi", [("llama", 0.0, 1.0), ("brasas", 0.2, 1.0), ("luna", 0.5, 1.0), ("brillo", 0.1, 0.9)])
def test_temblor_luz(tipo, lo, hi):
    v = np.array([fx.temblor_luz(tipo, t, 5) for t in T])
    assert lo <= v.min() and v.max() <= hi
    assert v.std() > 0.01                            # tiembla
    assert np.array_equal(v, np.array([fx.temblor_luz(tipo, t, 5) for t in T]))


def test_cruce_de_voladores():
    v = dict(tipo="murcielago", modo="cruzar", zona=[100, 80, 1040, 600], tam=12, cada=[5, 10], vel=90)
    a = fx.plan_cruces(v, 120.0, 145.0, 78, 0, 2)
    assert a == fx.plan_cruces(v, 120.0, 145.0, 78, 0, 2) and a != fx.plan_cruces(v, 120.0, 145.0, 79, 0, 2)
    assert len(a) >= 1
    ts, dur, sen, alt, cur = a[0]
    x, y, sx, sy, rot, vis = fx.volador(v, ts + dur / 2, 0, a)
    assert vis and 100 <= x <= 1040 and 80 <= y <= 600
    assert not fx.volador(v, ts - 0.1, 0, a)[-1] if ts - 0.1 > 120 else True
    assert 0.25 <= sx <= 1.0 and 0.6 <= sy <= 1.0


def test_rondar_siempre_visible():
    v = dict(tipo="polilla", modo="rondar", centro=[100, 100], radio=[20, 10], tam=8)
    for t in T[::10]:
        x, y, sx, sy, rot, vis = fx.volador(v, t, 0, [])
        assert vis and abs(x - 100) < 60 and abs(y - 100) < 30 and sy == 1.0


def test_malla_fija_el_pivote_y_estira_el_centro():
    w, h, piv = 50.0, 80.0, (25.0, 80.0)
    fxm, fym = fx.campo_malla(np.float32(25), np.float32(80), w, h, piv)
    assert abs(fxm) < 1e-6 and abs(fym) < 1e-6
    fxm, fym = fx.campo_malla(np.float32(25), np.float32(20), w, h, piv)
    assert fym == pytest.approx(-60)                # en el centro sube como la escala de Blender
    _, borde = fx.campo_malla(np.float32(0), np.float32(20), w, h, piv)
    assert abs(borde) < abs(fym)                    # los bordes suben menos


def test_afin_gira_alrededor_del_pivote():
    m = fx.afin((10, 20), rot=0.3, esc_y=1.1)
    assert m @ np.array([10, 20, 1]) == pytest.approx([10, 20, 1])
    # positivo = antihorario en pantalla: un punto a la derecha del pivote sube (y menor)
    assert (m @ np.array([20, 20, 1]))[1] < 20
    m = fx.afin((0, 0), dx=3, dy_arriba=2)
    assert m @ np.array([0, 0, 1]) == pytest.approx([3, -2, 1])


def test_mov_pieza_suma():
    mov = [{"tipo": "respirar", "amp": 0.01}, {"tipo": "deriva", "px": [2, 1]}, {"tipo": "cabeceo"}]
    r1 = fx.mov_pieza(mov, 3.3, 1.0, 2, [], [])
    assert r1 == fx.mov_pieza(mov, 3.3, 1.0, 2, [], [])
    assert r1[1] >= 1.0 and r1[0] != 0 and r1[2] != 0
