"""Orquesta escena → recorte → motor (compositor 2D o Blender de respaldo) → salidas."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

from . import capas as capas_mod
from . import escena as escena_mod
from .render import Compositor

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parent.parent
BLENDER = os.environ.get("BLENDER", "/opt/blender/blender")


def compositor(esc: escena_mod.Escena) -> Compositor:
    man = esc.manifiesto()
    return Compositor(capas_mod.cargar(esc.dir_titeres, man, esc.datos))


def blender(esc: escena_mod.Escena, salida: Path) -> dict:
    """Render de respaldo con Blender (escena_blender.py) en `salida`."""
    if not Path(BLENDER).exists():
        raise RuntimeError(f"no está Blender en {BLENDER} (bash herramientas/instalar_blender.sh)")
    esc.recortar()
    salida = Path(salida)
    shutil.rmtree(salida, ignore_errors=True)
    r = subprocess.run([BLENDER, "-b", "--factory-startup", "-P", str(AQUI / "escena_blender.py"), "--",
                        str(esc.dir_titeres), "--salida", str(salida)], capture_output=True, text=True)
    if r.returncode or not (salida / "meta.json").exists():
        raise RuntimeError(f"Blender falló con {esc.lamina}:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return json.loads((salida / "meta.json").read_text())


def cuadros(escena, salida=None, motor="titeres") -> dict:
    esc = escena_mod.cargar(escena)
    salida = Path(salida) if salida else esc.dir_titeres / "render"
    if motor == "blender":
        return blender(esc, salida)
    comp = compositor(esc)
    shutil.rmtree(salida, ignore_errors=True)
    return comp.escribir_cuadros(salida)


def clip(escena, salida, region="lamina", audio=True, motor="titeres") -> dict:
    """Clip mp4 de una escena (para revisar o comparar)."""
    esc = escena_mod.cargar(escena)
    wav = esc.dir_libro / "audio" / "mezcla.wav"
    wav = wav if audio and wav.exists() else None
    comp = compositor(esc)
    if motor == "blender":
        d = esc.dir_titeres / "render_blender"
        meta = blender(esc, d)
        info = clip_de_cuadros(comp, d, salida, region, wav)
        info.update(segundos_render=meta["segundos_render"], ms_por_cuadro=meta["ms_por_cuadro"], motor="blender")
    else:
        info = comp.escribir_clip(Path(salida), region=region, audio=wav)
        info["motor"] = "titeres"
    info.update(duracion_clip=duracion(salida, "v"), duracion_audio=duracion(salida, "a") if wav else None)
    return info


def clip_de_cuadros(comp: Compositor, d: Path, salida, region="lamina", wav=None) -> dict:
    """Arma un clip con cuadros ya renderizados (p. ej. los de Blender) para compararlos."""
    meta = json.loads((Path(d) / "meta.json").read_text())
    x0, y0 = meta["recuadro"][:2]
    orig = comp.R
    w, h = (comp.c.ancho, comp.c.alto) if region == "lamina" else (orig[2] - orig[0], orig[3] - orig[1])
    w2, h2 = w - w % 2, h - h % 2
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w2}x{h2}",
           "-r", str(comp.fps), "-i", "-"]
    if wav:
        partes = "".join(f"[1:a]atrim={a / comp.fps:.4f}:{(b + 1) / comp.fps:.4f},asetpts=PTS-STARTPTS[a{i}];"
                         for i, (a, b) in enumerate(comp.tramos))
        cmd += ["-i", str(wav), "-filter_complex", partes + "".join(f"[a{i}]" for i in range(len(comp.tramos)))
                + f"concat=n={len(comp.tramos)}:v=0:a=1[a]", "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709", str(salida)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in comp.cuadros():
        rec = cv2.imread(str(Path(d) / f"f{f:05d}.png"), cv2.IMREAD_GRAYSCALE)
        if region == "lamina":
            g = comp.c.base.copy(); g[y0:y0 + rec.shape[0], x0:x0 + rec.shape[1]] = rec
        else:
            g = np.zeros((h, w), np.uint8); hh, ww = min(h, rec.shape[0]), min(w, rec.shape[1]); g[:hh, :ww] = rec[:hh, :ww]
        p.stdin.write(np.ascontiguousarray(np.repeat(g[:h2, :w2, None], 3, axis=2)).tobytes())
    p.stdin.close(); p.wait()
    return dict(cuadros=comp.n_cuadros, ancho=w2, alto=h2)


def duracion(ruta, flujo="v") -> float | None:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", f"{flujo}:0", "-show_entries",
                        "stream=duration", "-of", "csv=p=0", str(ruta)], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def todas(libro, laminas=(), procesos=0, motor="titeres", forzar=False) -> dict:
    from . import revision
    return revision.capitulo(libro, list(laminas), procesos=procesos, motor=motor, forzar=forzar)
