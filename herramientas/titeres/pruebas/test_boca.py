import pytest

from boca import rhubarb


def test_apertura_por_forma():
    fs = [[0.0, 0.5, "X"], [0.5, 1.0, "D"], [1.0, 1.5, "A"]]
    ap = rhubarb.apertura(fs, 24, suavizado=0.0)
    assert "5" not in ap                         # reposo: cerrada
    assert ap["18"] == pytest.approx(1.0)        # D: muy abierta
    assert "33" not in ap                        # A (M/B/P): labios juntos


def test_suavizado_baja_despacio():
    ap = rhubarb.apertura([[0.0, 0.5, "D"], [0.5, 1.0, "X"]], 24, suavizado=0.35)
    assert 0 < ap["13"] < 1.0 and ap.get("14", 0) < ap["13"]


def test_todas_las_formas_tienen_apertura():
    assert set(rhubarb.APERTURA) == set("ABCDEFGHX")
    assert all(0 <= v <= 1 for v in rhubarb.APERTURA.values())
