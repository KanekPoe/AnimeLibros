"""Render de un capítulo, una lámina por proceso, con revisión automática.

Por cada lámina: recorta (si hace falta), renderiza los cuadros que lee animar.py, guarda
dos muestras (el primer cuadro y el de en medio) y revisa que no haya salido vacía. Si una
lámina falla, se anota y el resto sigue. Al final arma la hoja de contacto y reporte.json:

  revision/<libro>/muestras/<lámina>_inicio.png, <lámina>_medio.png
  revision/<libro>/hoja_contacto.png     (< 1 MB)
  revision/<libro>/reporte.json

(El plan proponía salidas/<cap>/, pero en este repo salidas/ está ignorada por git para
copias locales de lo publicable; revision/ sí va al repo.)
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np

from . import escena as escena_mod

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent.parent
FUENTES = [AQUI / n for n in ("render.py", "efectos.py", "capas.py", "recortar.py")]
ANCHO_MUESTRA = 300
VARIACION_MIN = 4.0          # desviación del gris del cuadro de en medio por debajo de esto = vacía


def dir_revision(libro: str) -> Path:
    return REPO / "revision" / libro


def al_dia(esc: escena_mod.Escena, motor: str) -> bool:
    meta = esc.dir_titeres / "render" / "meta.json"
    if not meta.exists() or json.loads(meta.read_text()).get("motor", "blender") != motor:
        return False
    deps = [esc.ruta] + (FUENTES if motor == "titeres" else [AQUI / "escena_blender.py", AQUI / "recortar.py"])
    return meta.stat().st_mtime > max(p.stat().st_mtime for p in deps)


def _render_lamina(ruta: str, motor: str, forzar: bool) -> dict:
    """Trabajo de un proceso: render de una lámina (o nada si está al día)."""
    cv2.setNumThreads(1)
    from . import motor as motor_mod
    esc = escena_mod.cargar(ruta)
    if not forzar and al_dia(esc, motor):
        meta = json.loads((esc.dir_titeres / "render" / "meta.json").read_text())
        meta["al_dia"] = True
        return meta
    return motor_mod.cuadros(ruta, esc.dir_titeres / "render", motor=motor)


def revisar(esc: escena_mod.Escena, meta: dict, salida: Path) -> tuple[str, str | None]:
    """Guarda las dos muestras y devuelve (estado, motivo)."""
    from . import capas as capas_mod
    d = esc.dir_titeres
    man = json.loads((d / "manifiesto.json").read_text(encoding="utf-8"))
    base = cv2.imread(str(d / "base.png"), cv2.IMREAD_GRAYSCALE)
    fs = [f for a, b in meta["tramos"] for f in range(a, b + 1)]
    x0, y0 = meta["recuadro"][:2]
    motivos = []
    for nombre, f in (("inicio", fs[0]), ("medio", fs[len(fs) // 2])):
        rec = cv2.imread(str(d / "render" / f"f{f:05d}.png"), cv2.IMREAD_GRAYSCALE)
        if rec is None:
            return "error", f"falta el cuadro {f}"
        g = base.copy(); g[y0:y0 + rec.shape[0], x0:x0 + rec.shape[1]] = rec
        h = round(g.shape[0] * ANCHO_MUESTRA / g.shape[1])
        cv2.imwrite(str(salida / f"{esc.lamina}_{nombre}.png"), cv2.resize(g, (ANCHO_MUESTRA, h), interpolation=cv2.INTER_AREA),
                    [cv2.IMWRITE_PNG_COMPRESSION, 9])
        if nombre == "medio" and float(g.std()) < VARIACION_MIN:
            motivos.append(f"el cuadro de en medio casi no tiene variación (desviación {g.std():.1f})")
    W, H = man["ancho"], man["alto"]
    for n, p in man["piezas"].items():
        a = capas_mod.leer_rgba(d / f"pieza_{n}.png")[..., 1]
        if (a > 0.1).sum() < 20:
            motivos.append(f"la pieza «{n}» no tiene píxeles visibles")
        px0, py0, px1, py1 = p["caja"]
        dentro = max(0, min(px1, W) - max(px0, 0)) * max(0, min(py1, H) - max(py0, 0))
        if dentro < 0.5 * max(1, (px1 - px0) * (py1 - py0)):
            motivos.append(f"la pieza «{n}» queda fuera del encuadre")
    return ("vacio", "; ".join(motivos)) if motivos else ("ok", None)


def hoja_contacto(libro: str, filas: list[dict], salida: Path, max_bytes: int = 1_000_000) -> Path:
    """Una celda por lámina (inicio | medio) con su nombre y estado; menos de 1 MB."""
    mu = Path(salida) / "muestras"
    celdas = []
    for r in filas:
        ims = [cv2.imread(str(mu / f"{r['lamina']}_{k}.png"), cv2.IMREAD_GRAYSCALE) for k in ("inicio", "medio")]
        ims = [im if im is not None else np.full((436, ANCHO_MUESTRA), 40, np.uint8) for im in ims]
        h = 436
        ims = [cv2.resize(im, (round(im.shape[1] * h / im.shape[0]), h), interpolation=cv2.INTER_AREA) for im in ims]
        par = np.hstack([ims[0], np.full((h, 4), 255, np.uint8), ims[1]])
        par = cv2.copyMakeBorder(par, 34, 6, 6, 6, cv2.BORDER_CONSTANT, value=255)
        color = cv2.cvtColor(par, cv2.COLOR_GRAY2BGR)
        tinta = {"ok": (40, 120, 40), "vacio": (0, 140, 230), "error": (30, 30, 200)}[r["estado"]]
        txt = f"{r['lamina']}  {r['estado']}"
        if r.get("ms_por_cuadro") is not None:
            txt += f"  {r['ms_por_cuadro']:.0f} ms/c"
        cv2.putText(color, txt, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, tinta, 2, cv2.LINE_AA)
        celdas.append(color)
    if not celdas:
        raise ValueError("no hay muestras")
    wmax = max(c.shape[1] for c in celdas); hmax = max(c.shape[0] for c in celdas)
    celdas = [cv2.copyMakeBorder(c, 0, hmax - c.shape[0], 0, wmax - c.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255))
              for c in celdas]
    cols = 6
    while len(celdas) % cols:
        celdas.append(np.full_like(celdas[0], 255))
    hoja = np.vstack([np.hstack(celdas[i:i + cols]) for i in range(0, len(celdas), cols)])
    ruta = salida / "hoja_contacto.png"
    escala = 1.0
    while True:   # reduce hasta que pese menos de 1 MB
        im = hoja if escala == 1.0 else cv2.resize(hoja, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA)
        cv2.imwrite(str(ruta), im, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        if ruta.stat().st_size < max_bytes or escala < 0.2:
            return ruta
        escala *= 0.85


def capitulo(libro: str, laminas: list[str] | None = None, procesos: int = 0, motor: str = "titeres",
             forzar: bool = False, aviso=print, dir_escenas: Path | None = None, salida: Path | None = None) -> dict:
    dir_esc = Path(dir_escenas) if dir_escenas else REPO / "libros" / libro / "escenas"
    rutas = sorted(dir_esc.glob("*.json"))
    if laminas:
        rutas = [r for r in rutas if r.stem in laminas]
    out = Path(salida) if salida else dir_revision(libro); (out / "muestras").mkdir(parents=True, exist_ok=True)
    procesos = procesos or os.cpu_count() or 1
    if motor == "blender":
        procesos = 1          # Blender ya usa todos los núcleos en una lámina
    # primero recortes (rápidos), en orden, para no correr recortar.py dos veces a la vez
    filas, t0 = {}, time.time()
    validas = []
    for r in rutas:
        try:
            esc = escena_mod.cargar(r); esc.recortar(); validas.append(r)
        except Exception as e:      # noqa: BLE001 — una lámina mala no frena el capítulo
            filas[r.stem] = dict(lamina=r.stem, estado="error", motor=motor, cuadros=0, segundos_render=None,
                                 ms_por_cuadro=None, motivo=f"{type(e).__name__}: {e}")
            aviso(f"AVISO {r.stem}: error al cargar o recortar: {e}")
    # las láminas largas primero, para repartir mejor
    def largo(r):
        try:
            m = json.loads((escena_mod.cargar(r).ruta_manifiesto).read_text())
            return -sum(b - a for a, b in m["tramos"])
        except Exception:   # noqa: BLE001
            return 0
    validas.sort(key=largo)
    # spawn y no fork: un fork después de que OpenCV arrancó sus hilos puede trabarse
    with ProcessPoolExecutor(procesos, mp_context=mp.get_context("spawn")) as ex:
        futuros = {ex.submit(_render_lamina, str(r), motor, forzar): r for r in validas}
        for fut in as_completed(futuros):
            r = futuros[fut]
            try:
                meta = fut.result()
                esc = escena_mod.cargar(r)
                estado, motivo = revisar(esc, meta, out / "muestras")
                filas[r.stem] = dict(lamina=r.stem, estado=estado, motor=meta.get("motor", motor),
                                     cuadros=sum(b - a + 1 for a, b in meta["tramos"]),
                                     segundos_render=meta.get("segundos_render"), ms_por_cuadro=meta.get("ms_por_cuadro"),
                                     motivo=motivo, **({"al_dia": True} if meta.get("al_dia") else {}))
                if estado != "ok":
                    aviso(f"AVISO {r.stem}: {estado}: {motivo}")
                else:
                    aviso(f"{r.stem}: ok, {filas[r.stem]['cuadros']} cuadros, {meta.get('ms_por_cuadro')} ms/cuadro"
                          + (" (ya estaba al día)" if meta.get("al_dia") else ""))
            except Exception as e:   # noqa: BLE001
                filas[r.stem] = dict(lamina=r.stem, estado="error", motor=motor, cuadros=0, segundos_render=None,
                                     ms_por_cuadro=None, motivo=f"{type(e).__name__}: {e}")
                aviso(f"AVISO {r.stem}: error: {e}\n{traceback.format_exc(limit=3)}")
    previo = out / "reporte.json"
    if laminas and previo.exists():   # corrida parcial: actualiza el reporte del capítulo, no lo reemplaza
        viejas = {f["lamina"]: f for f in json.loads(previo.read_text(encoding="utf-8")).get("laminas", [])}
        existentes = {r.stem for r in sorted(dir_esc.glob("*.json"))}
        filas = {**{k: v for k, v in viejas.items() if k in existentes}, **filas}
    lista = [filas[k] for k in sorted(filas)]
    total = time.time() - t0
    hechas = [f for f in lista if f["segundos_render"] and not f.get("al_dia")]
    reporte = dict(libro=libro, motor=motor, procesos=procesos, segundos_reloj=round(total, 1),
                   cuadros=sum(f["cuadros"] for f in lista),
                   segundos_render_suma=round(sum(f["segundos_render"] for f in hechas), 1),
                   resumen={e: sum(1 for f in lista if f["estado"] == e) for e in ("ok", "vacio", "error")},
                   laminas=lista)
    (out / "reporte.json").write_text(json.dumps(reporte, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        hoja_contacto(libro, lista, out)
    except Exception as e:   # noqa: BLE001
        aviso(f"AVISO: no se pudo armar la hoja de contacto: {e}")
    aviso(f"capítulo {libro}: {reporte['resumen']} en {total:.0f} s de reloj; reporte en {out / 'reporte.json'}")
    return reporte
