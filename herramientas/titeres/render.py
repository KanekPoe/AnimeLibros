"""Compositor 2D de títeres (NumPy + OpenCV): sustituye al render de Blender.

Para cada cuadro: el fondo ya está pintado (una sola vez, en luz lineal); se calculan
las poses con efectos.py, se deforman las piezas (malla suave para respirar,
cv2.warpAffine para girar y desplazar), se mezclan con alfa premultiplicado, se suman
las luces y encima van los voladores. Solo se compone el recuadro que se mueve.

Salidas:
  - cuadros PNG del recuadro + meta.json, el mismo contrato que usaba Blender
    (render/fNNNNN.png), que animar.py pega sobre base.png;
  - o un clip mp4, mandando los cuadros crudos a ffmpeg por una tubería.
"""
from __future__ import annotations

import json
import math
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

from . import efectos as fx
from .capas import Capas, a_lineal, a_srgb

PAD = 4          # margen alrededor de cada pieza para que la malla no recorte al estirar


def _t(x, y):
    return np.array([[1.0, 0, x], [0, 1.0, y], [0, 0, 1.0]])


_MEDIO = _t(0.5, 0.5); _MEDIO_INV = _t(-0.5, -0.5)


def a_indices(m):
    """Matriz en coordenadas continuas (centro del píxel = i + 0.5) a índices de píxel."""
    return _MEDIO_INV @ m @ _MEDIO


class Compositor:
    def __init__(self, capas: Capas, recuadro=None):
        self.c = capas
        man = capas.man
        self.fps = man["fps"]; self.K = man["escala"]
        self.tramos = [(int(round(a * self.fps)), int(round(b * self.fps))) for a, b in man["tramos"]]
        self.golpes = man.get("golpes", []); self.refranes = man.get("refranes", [])
        # azar con semilla, en el mismo orden que escena_blender.py (párpados, luego fases)
        rnd = fx.Azar(man["semilla"])
        t_total = max(b for a, b in self.tramos) / self.fps
        t_ini = min(a for a, b in self.tramos) / self.fps
        extra = [self.golpes[0] + 0.12, self.golpes[0] + 0.5] if self.golpes else []
        self.t_parp = {n: fx.tiempos_parpadeo(rnd, p["intervalo"], extra, t_total) for n, p in man["parpados"].items()}
        self.fases = {n: rnd.entre(0, 6.28) for n in man["piezas"]}
        self.cruces = [fx.plan_cruces(v, t_ini, t_total, man["semilla"], i, self.K) if v.get("modo") == "cruzar" else []
                       for i, v in enumerate(man["voladores"])]
        self.bocas = {p["pieza"]: p for p in man["bocas"].values()}
        self.R = tuple(recuadro or capas.recuadro())
        x0, y0, x1, y1 = self.R
        self.fondo = a_lineal(capas.base[y0:y1, x0:x1]).astype(np.float32)   # se pinta una sola vez
        # texturas con margen y campos de la malla de respiración (por unidad de estiramiento)
        self.tex, self.origen, self.campo = {}, {}, {}
        for n, p in capas.piezas.items():
            self.tex[n] = np.pad(p.tex, ((PAD, PAD), (PAD, PAD), (0, 0)))
            self.origen[n] = (p.caja[0] - PAD, p.caja[1] - PAD)
            if p.malla:
                h, w = self.tex[n].shape[:2]
                piv = (p.pivote[0] - self.origen[n][0], p.pivote[1] - self.origen[n][1])
                yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
                self.campo[n] = (xx, yy) + fx.campo_malla(xx, yy, w, h, piv)
        self.orden = capas.orden()

    # ---------------- poses ----------------
    def poses(self, f: int):
        """Matrices de mundo (coordenadas continuas de la lámina) de cada pieza en el cuadro f,
        y el estiramiento de malla de las que respiran."""
        t = f / self.fps
        man = self.c.man
        locales, estira = {}, {}
        for n, p in self.c.piezas.items():
            rot, ey, dx, dy = fx.mov_pieza(p.mov, t, self.fases[n], self.K, self.golpes, self.refranes)
            bo = self.bocas.get(n)
            if bo:
                bdy, brot = fx.boca(bo["env"], f, bo["abre_px"], bo["grados"])
                dy -= bdy; rot -= brot
            if p.malla:
                estira[n] = ey; ey = 1.0
            locales[n] = fx.afin(p.pivote, rot, ey, dx, dy)
        mundo = {}

        def m_de(n):
            if n not in mundo:
                p = self.c.piezas[n]
                m = locales[n]
                if p.padre:
                    pm = m_de(p.padre)
                    k = estira.get(p.padre, 1.0) - 1.0
                    if k:   # la hija sigue a la malla del padre en su punto de unión
                        q = self.c.piezas[p.padre]
                        ox, oy = self.origen[p.padre]
                        h, w = self.tex[p.padre].shape[:2]
                        piv = (q.pivote[0] - ox, q.pivote[1] - oy)
                        ddx, ddy = fx.campo_malla(np.float32(p.pivote[0] - ox), np.float32(p.pivote[1] - oy), w, h, piv)
                        m = _t(float(ddx) * k, float(ddy) * k) @ m
                    m = pm @ m
                mundo[n] = m
            return mundo[n]

        for n in man["piezas"]:
            m_de(n)
        return mundo, estira

    # ---------------- un cuadro ----------------
    def _pegar(self, acc, tex, m_cont, interp=cv2.INTER_LINEAR):
        """Deforma una textura (h, w, 2) con la matriz m_cont (textura -> lámina) y la mezcla encima."""
        x0, y0, x1, y1 = self.R
        m = a_indices(m_cont)
        h, w = tex.shape[:2]
        esq = m @ np.array([[0, w - 1, 0, w - 1], [0, 0, h - 1, h - 1], [1, 1, 1, 1]], float)
        bx0 = max(x0, int(math.floor(esq[0].min())) - 1); bx1 = min(x1, int(math.ceil(esq[0].max())) + 2)
        by0 = max(y0, int(math.floor(esq[1].min())) - 1); by1 = min(y1, int(math.ceil(esq[1].max())) + 2)
        if bx1 <= bx0 or by1 <= by0:
            return
        ml = _t(-bx0, -by0) @ m
        w2 = cv2.warpAffine(tex, ml[:2], (bx1 - bx0, by1 - by0), flags=interp, borderMode=cv2.BORDER_CONSTANT)
        reg = acc[by0 - y0:by1 - y0, bx0 - x0:bx1 - x0]
        reg *= 1.0 - w2[..., 1]
        reg += w2[..., 0]

    def cuadro_lineal(self, f: int) -> np.ndarray:
        t = f / self.fps
        x0, y0, x1, y1 = self.R
        acc = self.fondo.copy()
        mundo, estira = self.poses(f)
        for capa in self.orden:
            if hasattr(capa, "mov"):        # pieza
                n = capa.nombre
                tex = self.tex[n]
                k = estira.get(n, 1.0) - 1.0
                if k:
                    xx, yy, fxm, fym = self.campo[n]
                    tex = cv2.remap(tex, xx - k * fxm, yy - k * fym, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
                self._pegar(acc, tex, mundo[n] @ _t(*self.origen[n]))
            else:                            # párpado: baja desde su borde de arriba
                c = fx.parpadeo(t, self.t_parp[capa.nombre])
                if c < 0.02:
                    continue
                px0, py0, px1, py1 = capa.caja
                o = ((px0 + px1) / 2, py0)
                loc = _t(*o) @ np.diag([1.0, c, 1.0]) @ _t(-o[0], -o[1]) @ _t(px0, py0)
                base = mundo.get(capa.pieza, np.eye(3))
                self._pegar(acc, capa.tex, base @ loc)
        for i, L in enumerate(self.c.luces):
            lx0, ly0, lx1, ly1 = L.caja
            ax0, ay0 = max(lx0, x0), max(ly0, y0); ax1, ay1 = min(lx1, x1), min(ly1, y1)
            if ax1 > ax0 and ay1 > ay0:
                g = L.fuerza * fx.temblor_luz(L.tipo, t, i * 5)
                acc[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0] += L.alfa[ay0 - ly0:ay1 - ly0, ax0 - lx0:ax1 - lx0] * np.float32(g)
        for i, V in enumerate(self.c.voladores):
            x, y, sx, sy, rot, vis = fx.volador(V.datos, t, i, self.cruces[i])
            if not vis:
                continue
            th, tw = V.tex.shape[:2]
            tam = V.datos["tam"] * 4
            m = fx.afin((0.0, 0.0), rot, sy * tam / th, 0, 0, esc_x=sx * tam / tw)
            m = _t(x, y) @ m @ _t(-tw / 2, -th / 2)
            self._pegar(acc, V.tex, m)
        return acc

    def cuadro(self, f: int) -> np.ndarray:
        """Recuadro del cuadro f en gris sRGB uint8."""
        return a_srgb(self.cuadro_lineal(f))

    def lamina(self, f: int) -> np.ndarray:
        """La lámina entera del cuadro f (fondo + recuadro animado)."""
        g = self.c.base.copy()
        x0, y0, x1, y1 = self.R
        g[y0:y1, x0:x1] = self.cuadro(f)
        return g

    def cuadros(self):
        for a, b in self.tramos:
            yield from range(a, b + 1)

    @property
    def n_cuadros(self):
        return sum(b - a + 1 for a, b in self.tramos)

    # ---------------- salidas ----------------
    def escribir_cuadros(self, salida: Path, progreso=None) -> dict:
        """render/fNNNNN.png del recuadro + meta.json (contrato de animar.py)."""
        salida = Path(salida); salida.mkdir(parents=True, exist_ok=True)
        t0 = time.time(); t_comp = 0.0
        for i, f in enumerate(self.cuadros()):
            tc = time.time(); im = self.cuadro(f); t_comp += time.time() - tc
            cv2.imwrite(str(salida / f"f{f:05d}.png"), im, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            if progreso and i % 100 == 0:
                progreso(i, self.n_cuadros)
        dt = time.time() - t0
        n = self.n_cuadros
        meta = dict(fps=self.fps, tramos=self.tramos, recuadro=list(self.R), ancho=self.c.ancho, alto=self.c.alto,
                    s_por_cuadro=round(dt / n, 4), motor="titeres", segundos_render=round(dt, 2),
                    ms_por_cuadro=round(1000 * dt / n, 1), ms_componer=round(1000 * t_comp / n, 1))
        (salida / "meta.json").write_text(json.dumps(meta, indent=1))
        return meta

    def escribir_clip(self, salida: Path, region="lamina", audio: Path | None = None, crf=18, preset="medium") -> dict:
        """Clip mp4: cuadros crudos rgb24 por tubería a ffmpeg (+ el audio de esos tramos)."""
        x0, y0, x1, y1 = self.R
        w, h = (self.c.ancho, self.c.alto) if region == "lamina" else (x1 - x0, y1 - y0)
        w2, h2 = w - w % 2, h - h % 2
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w2}x{h2}",
               "-r", str(self.fps), "-i", "-"]
        if audio:
            cmd += ["-i", str(audio)]
            partes = "".join(f"[1:a]atrim={a / self.fps:.4f}:{(b + 1) / self.fps:.4f},asetpts=PTS-STARTPTS[a{i}];"
                             for i, (a, b) in enumerate(self.tramos))
            cmd += ["-filter_complex", partes + "".join(f"[a{i}]" for i in range(len(self.tramos)))
                    + f"concat=n={len(self.tramos)}:v=0:a=1[a]", "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
        cmd += ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-threads", "1", "-flags", "+bitexact", "-fflags", "+bitexact", str(salida)]
        Path(salida).parent.mkdir(parents=True, exist_ok=True)
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t0 = time.time(); t_comp = 0.0
        for f in self.cuadros():
            tc = time.time()
            g = self.lamina(f) if region == "lamina" else self.cuadro(f)
            t_comp += time.time() - tc
            p.stdin.write(np.ascontiguousarray(np.repeat(g[:h2, :w2, None], 3, axis=2)).tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError(f"ffmpeg falló ({p.returncode}) con {salida}")
        dt = time.time() - t0; n = self.n_cuadros
        return dict(cuadros=n, segundos_render=round(dt, 2), ms_por_cuadro=round(1000 * dt / n, 1),
                    ms_componer=round(1000 * t_comp / n, 1), ancho=w2, alto=h2)
