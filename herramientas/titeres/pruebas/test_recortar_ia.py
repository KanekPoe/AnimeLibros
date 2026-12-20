"""recortar_ia: caché (el segundo recorte no vuelve a correr los modelos) y respaldo al polígono.

Los modelos se sustituyen por funciones simples: aquí se prueba la lógica, no la red."""
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from titeres import escena

REPO = Path(__file__).resolve().parents[3]
HAY_DATOS = (escena.DATOS / "libros" / "el_cuervo" / "titeres" / "i011" / "manifiesto.json").exists()


@pytest.fixture
def falsos(monkeypatch):
    from recortar_ia import birefnet, lama, recorte

    def mascara(gris):          # «primer plano» = lo más oscuro del recorte
        return (gris < np.percentile(gris, 35)).astype(np.float32)

    def rellenar(gris, hueco):
        r = gris.copy(); r[hueco > 0] = 128; return r

    monkeypatch.setattr(birefnet, "mascara", mascara)
    monkeypatch.setattr(lama, "rellenar", rellenar)
    recorte.LLAMADAS.update(birefnet=0, lama=0)
    return recorte


@pytest.mark.skipif(not HAY_DATOS, reason="hace falta el recorte de El cuervo en datos/")
def test_cache_no_vuelve_a_correr_modelos(falsos, tmp_path):
    esc = REPO / "libros" / "el_cuervo" / "escenas" / "i011.json"
    a = falsos.recortar(esc, tmp_path / "a", dir_cache=tmp_path / "cache")
    n1 = dict(falsos.LLAMADAS)
    assert n1["birefnet"] >= 1 and n1["lama"] >= 1
    b = falsos.recortar(esc, tmp_path / "b", dir_cache=tmp_path / "cache")
    assert falsos.LLAMADAS == n1                      # todo salió de la caché
    for f in ("fondo_limpio.png", "base.png", "manifiesto.json", "recorte_ia.json"):
        assert (tmp_path / "b" / f).exists()
    assert (tmp_path / "a" / "fondo_limpio.png").read_bytes() == (tmp_path / "b" / "fondo_limpio.png").read_bytes()
    assert {n: p["metodo"] for n, p in a["piezas"].items()} == {n: p["metodo"] for n, p in b["piezas"].items()}
    man = json.loads((tmp_path / "b" / "manifiesto.json").read_text())
    for n in man["piezas"]:
        assert (tmp_path / "b" / "mascaras" / f"{n}.png").exists()


@pytest.mark.skipif(not HAY_DATOS, reason="hace falta el recorte de El cuervo en datos/")
def test_mascara_rara_vuelve_al_poligono(monkeypatch, falsos, tmp_path):
    from recortar_ia import birefnet
    monkeypatch.setattr(birefnet, "mascara", lambda g: np.zeros(g.shape, np.float32))   # la IA no encuentra nada
    inf = falsos.recortar(REPO / "libros" / "el_cuervo" / "escenas" / "i011.json", tmp_path / "c",
                          dir_cache=tmp_path / "cache2")
    assert all(p["metodo"] == "poligono" for p in inf["piezas"].values())
    assert all("polígono" in (p["motivo"] or "") for p in inf["piezas"].values())
