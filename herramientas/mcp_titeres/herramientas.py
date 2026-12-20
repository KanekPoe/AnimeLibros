"""Lo que hace cada herramienta del servidor MCP, sin MCP (se prueba directo).

Reglas: solo se tocan los JSON de escena de libros/<capítulo>/escenas/ y solo con los campos
permitidos; todo cambio se valida contra el esquema (titeres.escena.validar) antes de
guardarse, y se guarda de forma atómica. No hay ninguna herramienta que ejecute código suelto:
cada una llama a una función ya existente del pipeline.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))           # herramientas/

from rutas import DATOS, PUBLICAR  # noqa: E402
from titeres import escena as escena_mod  # noqa: E402

REPO = AQUI.parent.parent
NOMBRE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
CAMPOS_LUZ = {"tipo", "zonas", "halo", "fuerza", "claro", "halo_peso"}


class ErrorHerramienta(ValueError):
    pass


def _nombre(valor: str, que: str) -> str:
    if not isinstance(valor, str) or not NOMBRE.match(valor):
        raise ErrorHerramienta(f"{que} inválido: {valor!r} (solo minúsculas, números, - y _)")
    return valor


def dir_escenas(capitulo: str) -> Path:
    d = REPO / "libros" / _nombre(capitulo, "capítulo") / "escenas"
    if not d.is_dir():
        raise ErrorHerramienta(f"no hay escenas para el capítulo «{capitulo}»")
    return d


def ruta_escena(capitulo: str, lamina: str) -> Path:
    p = dir_escenas(capitulo) / f"{_nombre(lamina, 'lámina')}.json"
    if not p.exists():
        raise ErrorHerramienta(f"no existe la escena {capitulo}/{lamina}")
    return p


def leer(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def guardar(p: Path, datos: dict) -> None:
    """Valida contra el esquema y escribe de forma atómica (nunca deja un JSON a medias)."""
    escena_mod.validar(datos, p.name)
    if datos.get("lamina") != p.stem:
        raise escena_mod.EscenaInvalida(f"{p.name}: «lamina» no puede cambiar")
    texto = json.dumps(datos, indent=1, ensure_ascii=False) + "\n"
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=f".{p.stem}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(texto)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# ---------------------------------------------------------------- herramientas

def anima_lamina(capitulo: str, lamina: str, vista_previa: bool = True, datos: Path | None = None) -> dict:
    """Recorta (si hace falta), renderiza con el compositor y revisa una lámina. Actualiza
    revision/<capítulo>/ (muestras, reporte, hoja de contacto)."""
    from titeres import revision
    ruta_escena(capitulo, lamina)
    avisos = []
    rep = revision.capitulo(capitulo, laminas=[lamina], procesos=1, aviso=avisos.append)
    fila = next((f for f in rep["laminas"] if f["lamina"] == lamina), None)
    res = dict(capitulo=capitulo, lamina=lamina, resultado=fila, avisos=avisos)
    if vista_previa:
        m = revision.dir_revision(capitulo) / "muestras"
        res["muestras"] = [str(m / f"{lamina}_{c}.png") for c in ("inicio", "medio") if (m / f"{lamina}_{c}.png").exists()]
    return res


def cambia_luz(capitulo: str, lamina: str, parametros: dict) -> dict:
    """Cambia, agrega o quita una luz de la escena. parametros:
    {"indice": 0, "accion": "cambiar"|"agregar"|"quitar", y campos de luz: tipo, zonas, halo,
    fuerza, claro, halo_peso}. No renderiza: después se llama a anima_lamina."""
    p = ruta_escena(capitulo, lamina)
    if not isinstance(parametros, dict):
        raise ErrorHerramienta("parametros debe ser un objeto")
    par = dict(parametros)
    accion = par.pop("accion", "cambiar")
    indice = par.pop("indice", 0)
    extra = set(par) - CAMPOS_LUZ
    if extra:
        raise ErrorHerramienta(f"campos no permitidos: {sorted(extra)}; se aceptan {sorted(CAMPOS_LUZ)}, indice y accion")
    if accion not in ("cambiar", "agregar", "quitar"):
        raise ErrorHerramienta(f"accion inválida: {accion!r}")
    d = leer(p)
    nuevo = copy.deepcopy(d)
    luces = nuevo.setdefault("luces", [])
    if accion == "agregar":
        luces.append(par); indice = len(luces) - 1
    else:
        if not isinstance(indice, int) or not 0 <= indice < len(luces):
            raise ErrorHerramienta(f"indice fuera de rango: la escena tiene {len(luces)} luces")
        if accion == "quitar":
            luces.pop(indice)
        else:
            luces[indice].update(par)
    if not luces:
        nuevo.pop("luces")
    guardar(p, nuevo)
    return dict(capitulo=capitulo, lamina=lamina, accion=accion, indice=indice,
                antes=d.get("luces", []), despues=nuevo.get("luces", []), guardado=str(p.relative_to(REPO)),
                siguiente="anima_lamina para ver el cambio")


def recorta_de_nuevo(capitulo: str, lamina: str, pieza: str, prompt: str) -> dict:
    """Guarda prompt_recorte de la pieza y vuelve a recortar la lámina con IA (recortar_ia).
    El resultado queda en titeres_ia/<lámina>/, aparte de producción."""
    p = ruta_escena(capitulo, lamina)
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 300:
        raise ErrorHerramienta("prompt vacío o de más de 300 caracteres")
    d = leer(p)
    if pieza not in d.get("piezas", {}):
        raise ErrorHerramienta(f"la escena no tiene la pieza «{pieza}»; tiene {sorted(d.get('piezas', {}))}")
    nuevo = copy.deepcopy(d)
    nuevo["piezas"][pieza]["prompt_recorte"] = prompt.strip()
    guardar(p, nuevo)
    from recortar_ia import recorte
    inf = recorte.recortar(p)
    nota = None
    if not inf.get("sam3"):
        nota = ("SAM 3 no está disponible (su descarga pide una cuenta aprobada), así que el prompt queda "
                "guardado para cuando lo esté; el recorte se rehízo con BiRefNet guiado por la pieza actual")
    return dict(capitulo=capitulo, lamina=lamina, pieza=pieza, prompt=prompt.strip(),
                resultado=inf["piezas"].get(pieza), fondo=inf.get("fondo"), dir=inf.get("dir"), nota=nota)


def hoja_de_contacto(capitulo: str) -> dict:
    """Vuelve a armar la hoja de contacto desde el último reporte y las muestras."""
    from titeres import revision
    dir_escenas(capitulo)
    out = revision.dir_revision(capitulo)
    rep = out / "reporte.json"
    if not rep.exists():
        raise ErrorHerramienta(f"no hay reporte de {capitulo}: primero anima_lamina o python -m titeres todas")
    filas = leer(rep)["laminas"]
    ruta = revision.hoja_contacto(capitulo, filas, out)
    return dict(capitulo=capitulo, hoja=str(ruta), bytes=ruta.stat().st_size,
                resumen=leer(rep).get("resumen"))


def estado_render(capitulo: str, datos: Path | None = None) -> dict:
    """Estado de cada lámina (escena válida, recorte, render al día, revisión, planos) y del video."""
    from titeres import revision
    base = (datos or DATOS) / "libros" / capitulo
    rep_p = revision.dir_revision(capitulo) / "reporte.json"
    rep = {f["lamina"]: f for f in leer(rep_p)["laminas"]} if rep_p.exists() else {}
    laminas = []
    for r in sorted(dir_escenas(capitulo).glob("*.json")):
        fila = dict(lamina=r.stem)
        try:
            esc = escena_mod.cargar(r, datos)
            fila["escena"] = "válida"
            fila["recorte"] = "al día" if esc.recorte_vigente() else "pendiente"
            fila["render"] = "al día" if revision.al_dia(esc, "titeres") else "pendiente"
            pide = esc.datos.get("profundidad")
            if pide:
                j = base / "profundidad" / r.stem / "planos.json"
                fila["paralaje"] = "listo" if j.exists() and leer(j)["planos"] == pide.get("planos", 3) else "pendiente"
        except Exception as e:   # noqa: BLE001
            fila["escena"] = f"inválida: {e}"
        if r.stem in rep:
            fila["revision"] = rep[r.stem]["estado"]
            if rep[r.stem].get("motivo"):
                fila["motivo"] = rep[r.stem]["motivo"]
        laminas.append(fila)
    videos = []
    for v in sorted((PUBLICAR / capitulo).glob("*.mp4")) if (PUBLICAR / capitulo).is_dir() else []:
        videos.append(dict(archivo=v.name, mb=round(v.stat().st_size / 1e6, 1), modificado=int(v.stat().st_mtime)))
    pend = [f["lamina"] for f in laminas if f.get("render") != "al día" or f.get("escena") != "válida"]
    return dict(capitulo=capitulo, laminas=laminas, pendientes=pend, videos=videos,
                resumen=f"{len(laminas) - len(pend)}/{len(laminas)} láminas al día")
