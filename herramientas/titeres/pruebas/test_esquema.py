import copy
import json
from pathlib import Path

import pytest

from titeres import escena

REPO = Path(__file__).resolve().parents[3]
ESCENAS = sorted((REPO / "libros").glob("*/escenas/*.json"))
MINIMA = {"lamina": "i999", "piezas": {"a": {"poligono": [[0, 0], [10, 0], [10, 10]], "mov": [{"tipo": "respirar"}]}}}


@pytest.mark.parametrize("ruta", ESCENAS, ids=lambda p: p.stem)
def test_escenas_del_repo_validas(ruta):
    e = escena.cargar(ruta)
    assert e.lamina == ruta.stem
    assert e.dir_titeres.name == ruta.stem


def test_minima_valida():
    escena.validar(copy.deepcopy(MINIMA))


def test_campos_nuevos_opcionales():
    d = copy.deepcopy(MINIMA)
    d["piezas"]["a"]["prompt_recorte"] = "raven"
    d["piezas"]["a"]["mov"][0]["malla"] = False
    escena.validar(d)


@pytest.mark.parametrize("cambio, mensaje", [
    (lambda d: d["piezas"]["a"]["mov"].append({"tipo": "bailar"}), "bailar"),
    (lambda d: d["piezas"]["a"].update(padre="b"), "no existe"),
    (lambda d: d["piezas"]["a"].pop("poligono"), "piezas/a"),
    (lambda d: d.update(voladores=[{"tipo": "ave", "modo": "rondar", "tam": 4}]), "centro"),
    (lambda d: d.update(parpados={"x": {"centro": [1, 1], "radios": [1, 1], "pieza": "zz"}}), "no existe"),
    (lambda d: d["piezas"]["a"].update(colr=3), "colr"),
    (lambda d: d["piezas"]["a"]["mov"][0].update(amp=5), "amp"),
])
def test_errores_claros(cambio, mensaje):
    d = copy.deepcopy(MINIMA)
    cambio(d)
    with pytest.raises(escena.EscenaInvalida, match=mensaje):
        escena.validar(d)


def test_ciclo_de_padres():
    d = copy.deepcopy(MINIMA)
    d["piezas"]["b"] = {"poligono": [[0, 0], [1, 0], [1, 1]], "padre": "a"}
    d["piezas"]["a"]["padre"] = "b"
    with pytest.raises(escena.EscenaInvalida, match="ciclo"):
        escena.validar(d)


def test_nombre_de_archivo_coincide(tmp_path):
    p = tmp_path / "libros" / "x" / "escenas" / "i001.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps(MINIMA))
    with pytest.raises(escena.EscenaInvalida, match="lamina"):
        escena.cargar(p)


def test_json_mal_formado(tmp_path):
    p = tmp_path / "i999.json"; p.write_text("{ no es json")
    with pytest.raises(escena.EscenaInvalida, match="mal formado"):
        escena.cargar(p)
