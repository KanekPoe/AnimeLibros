"""Herramientas del servidor MCP: solo tocan JSON de escena, validan antes de guardar."""
import json

import pytest

from mcp_titeres import herramientas as h
from titeres.escena import EscenaInvalida

ESCENA = {"lamina": "i001", "escala": 2,
          "piezas": {"hombre": {"caja": [10, 10, 50, 80], "mov": [{"tipo": "respirar"}]}},
          "luces": [{"tipo": "llama", "zonas": [[0, 0, 20, 20]], "fuerza": 0.5}]}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    d = tmp_path / "libros" / "prueba" / "escenas"; d.mkdir(parents=True)
    (d / "i001.json").write_text(json.dumps(ESCENA, indent=1) + "\n")
    monkeypatch.setattr(h, "REPO", tmp_path)
    return d / "i001.json"


def test_cambia_luz(repo):
    r = h.cambia_luz("prueba", "i001", {"fuerza": 1.2, "tipo": "brasas"})
    d = json.loads(repo.read_text())
    assert d["luces"][0]["fuerza"] == 1.2 and d["luces"][0]["tipo"] == "brasas"
    assert r["antes"][0]["fuerza"] == 0.5


def test_agregar_y_quitar(repo):
    h.cambia_luz("prueba", "i001", {"accion": "agregar", "tipo": "luna", "zonas": [[5, 5, 9, 9]]})
    assert len(json.loads(repo.read_text())["luces"]) == 2
    h.cambia_luz("prueba", "i001", {"accion": "quitar", "indice": 0})
    h.cambia_luz("prueba", "i001", {"accion": "quitar", "indice": 0})
    assert "luces" not in json.loads(repo.read_text())


@pytest.mark.parametrize("par, error", [
    ({"fuerza": 9}, EscenaInvalida),                 # fuera del esquema
    ({"tipo": "laser"}, EscenaInvalida),
    ({"codigo": "import os"}, h.ErrorHerramienta),   # campo no permitido
    ({"indice": 3, "fuerza": 1}, h.ErrorHerramienta),
    ({"accion": "borrar_todo"}, h.ErrorHerramienta),
])
def test_cambio_invalido_no_guarda(repo, par, error):
    antes = repo.read_bytes()
    with pytest.raises(error):
        h.cambia_luz("prueba", "i001", par)
    assert repo.read_bytes() == antes
    assert not list(repo.parent.glob(".*.tmp"))


@pytest.mark.parametrize("cap, lam", [("../prueba", "i001"), ("prueba", "../../etc/passwd"), ("prueba", "i999"),
                                      ("Prueba", "i001"), ("prueba", "i001.json")])
def test_nombres(repo, cap, lam):
    with pytest.raises(h.ErrorHerramienta):
        h.ruta_escena(cap, lam)


def test_recorta_de_nuevo_valida(repo):
    with pytest.raises(h.ErrorHerramienta):
        h.recorta_de_nuevo("prueba", "i001", "gato", "un gato")
    with pytest.raises(h.ErrorHerramienta):
        h.recorta_de_nuevo("prueba", "i001", "hombre", "  ")


def test_recorta_de_nuevo_guarda_prompt(repo, monkeypatch):
    import recortar_ia.recorte as rec
    monkeypatch.setattr(rec, "recortar", lambda p: {"sam3": False, "piezas": {"hombre": {"metodo": "birefnet"}},
                                                     "fondo": "lama", "dir": "x"})
    r = h.recorta_de_nuevo("prueba", "i001", "hombre", "el hombre de levita")
    assert json.loads(repo.read_text())["piezas"]["hombre"]["prompt_recorte"] == "el hombre de levita"
    assert r["resultado"]["metodo"] == "birefnet" and "SAM 3" in r["nota"]


def test_estado_render(repo, tmp_path):
    r = h.estado_render("prueba", datos=tmp_path / "datos")
    assert r["laminas"][0]["escena"] == "válida" and r["pendientes"] == ["i001"]
