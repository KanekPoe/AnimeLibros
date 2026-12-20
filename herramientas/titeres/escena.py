"""Carga y valida una escena de títeres (libros/<libro>/escenas/<lámina>.json).

El formato es el mismo que ya usaban recortar.py y escena_blender.py (ver LEEME.md);
aquí solo se le pone un esquema para que un error de escritura dé un mensaje claro
en vez de un render raro. Los campos nuevos son todos opcionales.
"""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import jsonschema

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from rutas import DATOS  # noqa: E402

MOVIMIENTOS = ["respirar", "cabeceo", "balanceo", "aleteo", "deriva", "reaccion", "mirar"]
PUNTO = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
CAJA = {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}
PAR = {"type": "array", "items": {"type": "number", "minimum": 0}, "minItems": 2, "maxItems": 2}

ESQUEMA = {
    "type": "object",
    "required": ["lamina"],
    "patternProperties": {"^_": {}},
    "additionalProperties": False,
    "properties": {
        "lamina": {"type": "string", "pattern": "^[A-Za-z0-9_-]+$"},
        "escala": {"type": "integer", "minimum": 1, "maximum": 4},
        "semilla": {"type": "integer"},
        # opcional: paneo con paralaje en animar.py (planos de herramientas/profundidad)
        "profundidad": {"type": "object", "additionalProperties": False, "patternProperties": {"^_": {}},
                        "properties": {"planos": {"enum": [2, 3]},
                                       "fuerza": {"type": "number", "minimum": 0, "maximum": 1}}},
        "tramos": {"type": "array", "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}},
        "piezas": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "patternProperties": {"^_": {}},
                "additionalProperties": False,
                "anyOf": [{"required": ["poligono"]}, {"required": ["caja"]}],
                "properties": {
                    "poligono": {"type": "array", "items": PUNTO, "minItems": 3},
                    "caja": CAJA,
                    "umbral": {"type": "number", "minimum": 0, "maximum": 255},
                    "pivote": PUNTO,
                    "padre": {"type": ["string", "null"]},
                    "z": {"type": "number"},
                    "hueco": {"enum": [True, False, "boca"]},
                    "prompt_recorte": {"type": "string"},          # opcional, para recortar_ia (fase 4)
                    "mov": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["tipo"],
                            "properties": {
                                "tipo": {"enum": MOVIMIENTOS},
                                "amp": {"type": "number", "minimum": 0, "maximum": 0.2},
                                "periodo": {"type": "number", "exclusiveMinimum": 0},
                                "grados": {"type": "number"},
                                "vel": {"type": "number"},
                                "hz": {"type": "number"},
                                "px": PUNTO,
                                "evento": {"enum": ["golpes", "refranes"]},
                                "baja": {"type": "number", "exclusiveMinimum": 0},
                                "resto": {"type": "number", "minimum": 0, "maximum": 1},
                                "malla": {"type": "boolean"},           # opcional: respirar con malla (por defecto sí)
                            },
                            "additionalProperties": False,
                        },
                    },
                },
            },
        },
        "parpados": {
            "type": "object",
            "additionalProperties": {
                "type": "object", "required": ["centro", "radios", "pieza"], "additionalProperties": False,
                "properties": {"centro": PUNTO, "radios": PAR, "pieza": {"type": "string"},
                               "intervalo": PAR},
            },
        },
        "bocas": {
            "type": "object",
            "additionalProperties": {
                "type": "object", "required": ["pieza", "abre_px"], "additionalProperties": False,
                "properties": {"pieza": {"type": "string"}, "abre_px": {"type": "number", "minimum": 0},
                               "grados": {"type": "number"},
                               "enunciados": {"type": "array", "items": {"type": "integer"}},
                               "refranes": {"type": "boolean"},
                               "metodo": {"enum": ["volumen", "rhubarb"]}},   # opcional (fase 5)
            },
        },
        "luces": {
            "type": "array",
            "items": {
                "type": "object", "required": ["zonas"], "additionalProperties": False,
                "properties": {"tipo": {"enum": ["llama", "brasas", "luna", "brillo"]},
                               "zonas": {"type": "array", "items": CAJA, "minItems": 1},
                               "halo": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                               "fuerza": {"type": "number", "minimum": 0, "maximum": 2},
                               "claro": {"type": "number"}, "halo_peso": {"type": "number"}},
            },
        },
        "voladores": {
            "type": "array",
            "items": {
                "type": "object", "required": ["tipo", "modo", "tam"], "additionalProperties": False,
                "properties": {"tipo": {"enum": ["polilla", "ave", "murcielago"]},
                               "modo": {"enum": ["rondar", "cruzar"]},
                               "centro": PUNTO, "radio": PAR, "zona": CAJA,
                               "tam": {"type": "number", "exclusiveMinimum": 0},
                               "cada": PAR, "vel": {"type": "number", "exclusiveMinimum": 0},
                               "aleteo_hz": {"type": "number"}},
                "allOf": [
                    {"if": {"properties": {"modo": {"const": "rondar"}}}, "then": {"required": ["centro", "radio"]}},
                    {"if": {"properties": {"modo": {"const": "cruzar"}}}, "then": {"required": ["zona"]}},
                ],
            },
        },
    },
}


class EscenaInvalida(ValueError):
    pass


def validar(d: dict, nombre: str = "escena") -> dict:
    """Valida contra el esquema y las referencias cruzadas (padres, piezas de párpados y bocas)."""
    errores = sorted(jsonschema.Draft202012Validator(ESQUEMA).iter_errors(d), key=lambda e: list(e.path))
    if errores:
        e = errores[0]
        donde = "/".join(str(p) for p in e.path) or "(raíz)"
        raise EscenaInvalida(f"{nombre}: {donde}: {e.message}")
    piezas = d.get("piezas", {})
    for n, p in piezas.items():
        if p.get("padre") and p["padre"] not in piezas:
            raise EscenaInvalida(f"{nombre}: piezas/{n}/padre: no existe la pieza «{p['padre']}»")
    for grupo in ("parpados", "bocas"):
        for n, p in d.get(grupo, {}).items():
            if p["pieza"] not in piezas:
                raise EscenaInvalida(f"{nombre}: {grupo}/{n}/pieza: no existe la pieza «{p['pieza']}»")
    # sin ciclos en la jerarquía
    for n in piezas:
        vistos, x = set(), n
        while x:
            if x in vistos:
                raise EscenaInvalida(f"{nombre}: piezas/{n}: la jerarquía de padres tiene un ciclo")
            vistos.add(x); x = piezas[x].get("padre")
    return d


@dataclass
class Escena:
    ruta: Path            # el JSON de escena (en git)
    datos: dict           # su contenido, ya validado
    libro: str
    dir_libro: Path       # datos/libros/<libro>
    dir_titeres: Path     # datos/libros/<libro>/titeres/<lámina> (salida de recortar.py)

    @property
    def lamina(self) -> str:
        return self.datos["lamina"]

    @property
    def ruta_manifiesto(self) -> Path:
        return self.dir_titeres / "manifiesto.json"

    def recorte_vigente(self) -> bool:
        m = self.ruta_manifiesto
        return m.exists() and m.stat().st_mtime >= max(self.ruta.stat().st_mtime, (AQUI / "recortar.py").stat().st_mtime)

    def recortar(self, forzar: bool = False) -> None:
        """Corre recortar.py si falta el recorte o la escena es más nueva."""
        if forzar or not self.recorte_vigente():
            subprocess.run([sys.executable, str(AQUI / "recortar.py"), "--libro", str(self.dir_libro),
                            "--escena", str(self.ruta)], check=True)

    def manifiesto(self) -> dict:
        self.recortar()
        return json.loads(self.ruta_manifiesto.read_text(encoding="utf-8"))


def cargar(ruta: str | Path, datos_dir: Path | None = None) -> Escena:
    ruta = Path(ruta).resolve()
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise EscenaInvalida(f"{ruta.name}: JSON mal formado: {e}") from e
    validar(d, ruta.name)
    if d["lamina"] != ruta.stem:
        raise EscenaInvalida(f"{ruta.name}: «lamina» dice {d['lamina']!r} pero el archivo es {ruta.stem}")
    libro = ruta.parent.parent.name          # libros/<libro>/escenas/<lámina>.json
    base = (datos_dir or DATOS) / "libros" / libro
    return Escena(ruta, d, libro, base, base / "titeres" / d["lamina"])
