import hashlib
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from titeres import capas as capas_mod
from titeres.render import Compositor

REF = Path(__file__).parent / "referencia"


def comp_de(d, man, **kw):
    return Compositor(capas_mod.cargar(d, man), **kw)


def test_srgb_ida_y_vuelta():
    g = np.arange(256, dtype=np.uint8)
    assert np.abs(capas_mod.a_srgb(capas_mod.a_lineal(g)).astype(int) - g).max() <= 1


def test_mascara_erosionada_y_premultiplicada(escena_sintetica):
    d, _ = escena_sintetica
    tex = capas_mod.leer_rgba(d / "pieza_cabeza.png", erosion=1)
    sin = capas_mod.leer_rgba(d / "pieza_cabeza.png", erosion=0)
    assert tex[..., 1].sum() < sin[..., 1].sum()
    assert np.all(tex[..., 0] <= tex[..., 1] + 1e-6)          # premultiplicado: color ≤ alfa


def test_repetible(escena_sintetica):
    d, man = escena_sintetica
    a = [comp_de(d, man).cuadro(f) for f in (24, 40, 60)]
    b = [comp_de(d, man).cuadro(f) for f in (24, 40, 60)]
    assert all(np.array_equal(x, y) for x, y in zip(a, b))


def test_se_mueve_y_las_piezas_se_ven(escena_sintetica):
    d, man = escena_sintetica
    c = comp_de(d, man)
    a, b = c.cuadro(24).astype(int), c.cuadro(60).astype(int)
    assert np.abs(a - b).mean() > 0.3
    # la cabeza (gris 90) tapa el fondo claro donde está
    x0, y0 = c.R[:2]
    assert c.cuadro(24)[77 - y0, 85 - x0] < 130


def test_la_luz_suma(escena_sintetica):
    d, man = escena_sintetica
    c = comp_de(d, man)
    x0, y0 = c.R[:2]
    reg = lambda im: im[40 - y0:60 - y0, 160 - x0:180 - x0].astype(int)
    assert reg(c.cuadro(30)).mean() > reg(c.c.base[y0:, x0:]).mean() + 5


def test_parpado_se_cierra(escena_sintetica):
    d, man = escena_sintetica
    c = comp_de(d, man)
    from titeres import efectos as fx
    f = next(f for f in c.cuadros() if fx.parpadeo(f / 24, c.t_parp["ojo"]) > 0.8)
    cerrado = c.cuadro(f).astype(int)
    c.t_parp["ojo"] = []
    abierto = c.cuadro(f).astype(int)
    dif = np.abs(cerrado - abierto)
    ys, xs = np.nonzero(dif > 2)
    x0, y0 = c.R[:2]
    assert len(ys) > 5
    assert 60 <= ys.min() + y0 and ys.max() + y0 <= 85 and 70 <= xs.min() + x0 and xs.max() + x0 <= 100   # el ojo, con la cabeza girada


def test_recuadro_contiene_lo_que_se_mueve(escena_sintetica):
    d, man = escena_sintetica
    c = comp_de(d, man)
    x0, y0, x1, y1 = c.R
    assert x0 <= 60 - 20 and y0 <= 30 and x1 >= 190 and y1 <= 180


def test_clip_identico_y_de_la_duracion_justa(escena_sintetica, tmp_path):
    d, man = escena_sintetica
    hs = []
    for i in range(2):
        out = tmp_path / f"c{i}.mp4"
        info = comp_de(d, man).escribir_clip(out, region="lamina", preset="ultrafast")
        hs.append(hashlib.md5(out.read_bytes()).hexdigest())
    assert hs[0] == hs[1]
    assert info["cuadros"] == 49            # 1.0 s a 3.0 s a 24 fps, inclusive


def test_cuadro_de_referencia(escena_sintetica):
    """Compara contra una imagen guardada (tolerancia por diferencias de versión de OpenCV)."""
    d, man = escena_sintetica
    im = comp_de(d, man).lamina(40)
    ref = REF / "sintetica_f40.png"
    if os.environ.get("REGENERAR_REFERENCIA") or not ref.exists():
        REF.mkdir(exist_ok=True); cv2.imwrite(str(ref), im)
        pytest.skip("referencia regenerada")
    r = cv2.imread(str(ref), cv2.IMREAD_GRAYSCALE)
    dif = np.abs(im.astype(int) - r.astype(int))
    assert dif.mean() < 0.5 and np.percentile(dif, 99.5) <= 6
