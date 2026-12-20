"""Servidor MCP (stdio) de títeres. Uso: python -m mcp_titeres  (desde herramientas/)

Herramientas: anima_lamina, cambia_luz, recorta_de_nuevo, hoja_de_contacto, estado_render.
Solo actúan sobre los JSON de escena (validados antes de guardar) y llaman a funciones del
pipeline; ninguna ejecuta código suelto.
"""
from __future__ import annotations

import functools
import json

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from titeres.escena import EscenaInvalida

from . import herramientas as h

servidor = MCPServer(
    "animalibros-titeres",
    instructions="Títeres de AnimaLibros. capitulo = nombre del libro (p. ej. el_cuervo); lamina = iNNN. "
                 "Cambia la escena con cambia_luz o recorta_de_nuevo y luego mírala con anima_lamina.",
)


def _avisa(fn):
    """Los errores previstos (escena inválida, parámetro mal) llegan al cliente con su motivo."""
    @functools.wraps(fn)
    def envuelta(*a, **k):
        try:
            return fn(*a, **k)
        except (h.ErrorHerramienta, EscenaInvalida, FileNotFoundError) as e:
            raise ToolError(str(e)) from e
    return envuelta


def _texto(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, indent=1)


@servidor.tool()
@_avisa
def anima_lamina(capitulo: str, lamina: str, vista_previa: bool = True) -> list:
    """Renderiza una lámina con el compositor de títeres y la revisa (no vacía, piezas visibles).
    Con vista_previa devuelve también el primer cuadro y el de en medio."""
    r = h.anima_lamina(capitulo, lamina, vista_previa)
    salida = [_texto(r)]
    for m in r.get("muestras", []):
        salida.append(Image(path=m))
    return salida


@servidor.tool()
@_avisa
def cambia_luz(capitulo: str, lamina: str, parametros: dict) -> str:
    """Cambia, agrega o quita una luz de la escena. parametros: {"indice": 0, "accion":
    "cambiar"|"agregar"|"quitar", "tipo": "llama"|"brasas"|"luna"|"brillo", "zonas": [[x0,y0,x1,y1]],
    "fuerza": 0..2, "halo": [r,r,r], "claro": n, "halo_peso": n}. Valida antes de guardar."""
    return _texto(h.cambia_luz(capitulo, lamina, parametros))


@servidor.tool()
@_avisa
def recorta_de_nuevo(capitulo: str, lamina: str, pieza: str, prompt: str) -> str:
    """Guarda el prompt de recorte de una pieza y vuelve a recortar la lámina con IA
    (BiRefNet + LaMa; SAM 3 cuando esté disponible). El resultado queda aparte de producción."""
    return _texto(h.recorta_de_nuevo(capitulo, lamina, pieza, prompt))


@servidor.tool()
@_avisa
def hoja_de_contacto(capitulo: str) -> list:
    """Arma la hoja de contacto del capítulo (dos muestras por lámina, marcadas si fallaron)."""
    r = h.hoja_de_contacto(capitulo)
    return [_texto(r), Image(path=r["hoja"])]


@servidor.tool()
@_avisa
def estado_render(capitulo: str) -> str:
    """Qué láminas están al día, cuáles faltan, el resultado de la revisión y los videos publicados."""
    return _texto(h.estado_render(capitulo))


def main():
    servidor.run()


if __name__ == "__main__":
    main()
