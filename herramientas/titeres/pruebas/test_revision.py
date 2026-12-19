"""Una lámina que falla se reporta y el resto del capítulo termina."""
import json
import shutil
from pathlib import Path

import pytest

from titeres import escena, revision

REPO = Path(__file__).resolve().parents[3]
I001 = REPO / "libros" / "el_cuervo" / "escenas" / "i001.json"


@pytest.mark.skipif(not (escena.DATOS / "libros" / "el_cuervo" / "guion.json").exists(),
                    reason="hace falta el capítulo de prueba en datos/")
def test_lamina_que_falla_no_frena_el_capitulo(tmp_path):
    esc = tmp_path / "libros" / "el_cuervo" / "escenas"; esc.mkdir(parents=True)
    shutil.copy(I001, esc / "i001.json")
    (esc / "i002.json").write_text('{"lamina": "i002", "piezas": {"x": {"poligono": [[0,0],[1,0],[1,1]], "mov": [{"tipo": "bailar"}]}}}')
    (esc / "i026.json").write_text('{"lamina": "i026"}')        # válida, pero no hay ilustración i026
    avisos = []
    rep = revision.capitulo("el_cuervo", procesos=2, aviso=avisos.append, dir_escenas=esc, salida=tmp_path / "rev")
    est = {f["lamina"]: f["estado"] for f in rep["laminas"]}
    assert est == {"i001": "ok", "i002": "error", "i026": "error"}
    assert any("i002" in a and "bailar" in a for a in avisos)
    r = json.loads((tmp_path / "rev" / "reporte.json").read_text())
    assert r["resumen"] == {"ok": 1, "vacio": 0, "error": 2}
    for f in r["laminas"]:
        assert set(f) >= {"lamina", "estado", "motor", "cuadros", "segundos_render", "ms_por_cuadro", "motivo"}
    assert (tmp_path / "rev" / "muestras" / "i001_medio.png").exists()
    assert (tmp_path / "rev" / "hoja_contacto.png").stat().st_size < 1_000_000
