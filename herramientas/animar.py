#!/usr/bin/env python3
"""Animación tipo "libro ilustrado animado" a partir de guion.json + láminas.

Composición 16:9 (diseño "completa", por defecto): la lámina cubre toda la pantalla
(cámara lenta que recorre la lámina de arriba abajo, centrada en los títeres, parpadeo
de vela, niebla) y el verso que se está diciendo aparece abajo, sobre una franja oscura
degradada. Con --diseno ventana se usa el diseño anterior: la lámina en una ventana a la
izquierda y la estrofa entera a la derecha. Polvo, grano y viñeta en los dos. Todo en CPU
(Pillow + numpy) y por tramos en paralelo.

Uso (T440s):
  PY=/mnt/contenido/anime_3412/venv/bin/python
  $PY animar.py --libro .../el_cuervo --calidad borrador      # 960x540, 12 fps
  $PY animar.py --libro .../el_cuervo --calidad final         # 1920x1080, 24 fps
  $PY animar.py --libro ... --calidad final --solo 120,150 --png muestra   # cuadros sueltos (s)
  $PY animar.py --libro ... --calidad final --tramo 23,28                  # solo ese tramo (s)

Si existe <libro>/titeres/<lámina>/render/meta.json (escena de títeres hecha en Blender,
ver herramientas/titeres/), en ese intervalo de tiempo la lámina estática se sustituye por
los cuadros animados; el acabado (entintado, cámara, niebla, versos, polvo, grano) es el mismo.
Si la escena pide «profundidad» y hay planos en <libro>/profundidad/<lámina>/ (python -m
profundidad), la cámara mueve cada plano a su ritmo (paralaje).
"""
import argparse, hashlib, json, math, os, re, subprocess, sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

FUENTE = "/usr/share/fonts/truetype/freefont/FreeSerif.ttf"
FUENTE_IT = "/usr/share/fonts/truetype/freefont/FreeSerifItalic.ttf"

OSCURO = np.array([16, 12, 9], np.float32)       # tinta
CLARO = np.array([236, 223, 198], np.float32)    # papel
FONDO = (13, 11, 9)
C_VIVO = np.array([238, 228, 208], np.float32)
C_TENUE = np.array([128, 118, 104], np.float32)
C_ROJO = np.array([196, 52, 40], np.float32)
REFRAN = re.compile(r"«?¡\s*[Nn]unca (?:más|jamás)!»?")
COLA = 6.0          # segundos de cierre después de la narración
GRANO = 2.0         # amplitud del grano (antes 5.5: pesaba ~3x más sin aportar nada visible)
GRANO_HZ = 12       # cambios de grano por segundo

CALIDADES = {"borrador": (0.5, 12, 26, "veryfast"), "final": (1.0, 24, 19, "medium")}


def suave(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


class Escena:
    def __init__(self, libro, S, fps, diseno="completa", texto="minimo"):
        self.libro = Path(libro); self.S = S; self.fps = fps; self.diseno = diseno; self.texto = texto
        self.W, self.H = int(1920 * S), int(1080 * S)
        g = json.loads((self.libro / "guion.json").read_text(encoding="utf-8"))
        self.enun = [e for e in g["enunciados"] if e["lineas"]]
        self.titulo = g["enunciados"][0]
        self.dur_voz = g["duracion"]
        self.dur = self.dur_voz + COLA
        self.nfr = int(math.ceil(self.dur * fps))
        self._laminas()
        self._estrofas()
        self.cache = {}
        self.animadas = {}       # lámina -> meta de su render de títeres
        for m in (self.libro / "titeres").glob("*/render/meta.json"):
            self.animadas[m.parent.parent.name] = json.loads(m.read_text())
        self.cache_anim = {}
        rng = np.random.default_rng(7)
        self.fondo = self._fondo(rng)
        self.vineta = self._vineta()
        # grano ligero: poca amplitud, generado a media resolución (más suave) y cambiando a 12 Hz;
        # el grano fino que cambia cada cuadro no se ve tras la compresión de YouTube y triplica el peso
        gh, gw = self.H // 2, self.W // 2
        self.grano = [np.asarray(Image.fromarray(np.clip(rng.normal(128, GRANO * 1.6, (gh, gw)), 0, 255).astype(np.uint8))
                                 .resize((self.W, self.H), Image.BILINEAR), np.float32)[..., None] - 128.0
                      for _ in range(8)]
        n = 70
        self.polvo = dict(x=rng.uniform(0, 1, n), y=rng.uniform(0, 1, n), vx=rng.uniform(-0.004, 0.006, n),
                          vy=rng.uniform(-0.012, -0.002, n), r=rng.uniform(0.8, 2.4, n), a=rng.uniform(0.10, 0.35, n),
                          f=rng.uniform(0.1, 0.5, n), ph=rng.uniform(0, 6.28, n))
        if diseno == "completa":
            win_w, win_h = self.W, self.H
            self.win = (0, 0, win_w, win_h)
            self.mask_win = np.ones((1, 1, 1), np.float32)
            self.niebla = self._niebla(rng, int(win_w * 1.3), int(win_h * 1.3), 28 * S)
            # franja oscura degradada abajo, para leer los versos sobre la lámina
            y = np.arange(self.H, dtype=np.float32) / self.H
            if texto == "minimo":     # solo una franja baja y suave: la imagen manda
                self.banda = (1.0 - 0.55 * np.clip((y - 0.8) / 0.18, 0, 1) ** 1.5)[:, None, None].astype(np.float32)
            else:
                self.banda = (1.0 - 0.78 * np.clip((y - 0.6) / 0.3, 0, 1) ** 1.3)[:, None, None].astype(np.float32)
        else:
            win_w, win_h = int(660 * S), int(950 * S)
            self.win = (int(95 * S), (self.H - win_h) // 2, win_w, win_h)
            self.mask_win = self._mascara(win_w, win_h, int(46 * S))
            self.niebla = self._niebla(rng, int(win_w * 1.6), int(win_h * 1.6), 28 * S)

    # ---------- preparación ----------
    def _laminas(self):
        cambios, prev = [], None
        for e in self.enun:
            if e["lamina"] != prev:
                cambios.append([e["ini"] - 0.35, e["lamina"]]); prev = e["lamina"]
        for i, c in enumerate(cambios):
            c.append(cambios[i + 1][0] if i + 1 < len(cambios) else self.enun[-1]["fin"] + 1.2)
        self.tramos = cambios      # [inicio, lamina, fin]
        self.refranes = [e.get("personaje_ini", e["ini"]) for e in self.enun if e["voz"].startswith("Dijo el cuervo") or REFRAN.search(" ".join(e["lineas"][-1:]))]

    def _estrofas(self):
        est = {}
        for e in self.enun:
            est.setdefault(e["estrofa"], []).append(e)
        self.est = [est[k] for k in sorted(est)]

    def _fondo(self, rng):
        h, w = self.H, self.W
        base = np.zeros((h, w, 3), np.float32) + np.array(FONDO, np.float32)
        ruido = Image.fromarray((rng.uniform(0, 255, (h // 8, w // 8))).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        ruido = np.asarray(ruido.filter(ImageFilter.GaussianBlur(6 * self.S)), np.float32)[..., None] / 255.0
        return np.clip(base + (ruido - 0.5) * 10, 0, 255)

    def _vineta(self):
        y, x = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        dx, dy = (x - self.W / 2) / (self.W / 2), (y - self.H / 2) / (self.H / 2)
        d = np.sqrt(dx * dx * 0.9 + dy * dy * 1.1)
        return (1.0 - 0.42 * np.clip(d - 0.35, 0, 1) ** 1.6)[..., None].astype(np.float32)

    def _mascara(self, w, h, borde):
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rectangle([borde, borde, w - borde, h - borde], fill=255)
        m = m.filter(ImageFilter.GaussianBlur(borde * 0.55))
        return np.asarray(m, np.float32)[..., None] / 255.0

    def _niebla(self, rng, w, h, sigma):
        from scipy.ndimage import gaussian_filter
        capas = []
        for s in (sigma, sigma * 2.6):
            r = gaussian_filter(rng.normal(0, 1, (h, w)), s)
            r = (r - r.min()) / (r.max() - r.min())
            capas.append(r.astype(np.float32))
        return capas

    def _niveles(self, nombre):
        """Niveles del autocontraste de la lámina estática: se aplican igual a sus cuadros animados."""
        clave = ("niv", nombre)
        if clave not in self.cache:
            h = Image.open(self.libro / "fuente/ilustraciones" / f"{nombre}.jpg").convert("L").histogram()
            tot = sum(h); corte = tot * 0.004
            lo = next(i for i in range(256) if sum(h[:i + 1]) > corte)
            hi = next(i for i in range(255, -1, -1) if sum(h[i:]) > corte)
            self.cache[clave] = (lo, max(hi, lo + 1))
        return self.cache[clave]

    def lamina_animada(self, nombre, alto, t):
        """Lámina con títeres: base.png (huecos rellenados) + el recuadro animado del cuadro t."""
        m = self.animadas.get(nombre)
        if not m:
            return None
        f = int(round(t * m["fps"]))
        if not any(a <= f <= b for a, b in m["tramos"]):
            return None
        clave = (nombre, alto, f)
        if clave not in self.cache_anim:
            if len(self.cache_anim) > 6:
                self.cache_anim.pop(next(iter(self.cache_anim)))
            d = self.libro / "titeres" / nombre
            kb = ("base", nombre)
            if kb not in self.cache:
                self.cache[kb] = np.asarray(Image.open(d / "base.png").convert("L"), np.float32)
            g = self.cache[kb].copy()
            rec = np.asarray(Image.open(d / "render" / f"f{f:05d}.png").convert("L"), np.float32)
            x0, y0 = m["recuadro"][0], m["recuadro"][1]
            h, w = rec.shape
            km = ("pluma", nombre, h, w)
            if km not in self.cache:   # borde suave del recuadro para que no se note la costura
                yy, xx = np.mgrid[0:h, 0:w]
                dist = np.minimum.reduce([xx, yy, w - 1 - xx, h - 1 - yy]).astype(np.float32)
                self.cache[km] = np.clip(dist / 10.0, 0, 1)
            pl = self.cache[km]
            reg = g[y0:y0 + h, x0:x0 + w]
            reg += (rec[:reg.shape[0], :reg.shape[1]] - reg) * pl[:reg.shape[0], :reg.shape[1]]
            im = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8))
            k = alto / im.height
            if im.height != alto:
                im = im.resize((int(im.width * k), alto), Image.LANCZOS)
            lo, hi = self._niveles(nombre)
            a = np.clip((np.asarray(im, np.float32) - lo) / (hi - lo), 0, 1)[..., None]
            rgb = OSCURO + (CLARO - OSCURO) * (a ** 1.05)
            self.cache_anim[clave] = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
        return self.cache_anim[clave]

    def lamina(self, nombre, alto, t=None):
        if t is not None:
            anim = self.lamina_animada(nombre, alto, t)
            if anim is not None:
                return anim
        clave = (nombre, alto)
        if clave not in self.cache:
            im = Image.open(self.libro / "fuente/ilustraciones" / f"{nombre}.jpg").convert("L")
            im = ImageOps.autocontrast(im, cutoff=0.4)
            k = alto / im.height
            im = im.resize((int(im.width * k), alto), Image.LANCZOS)
            im = im.filter(ImageFilter.UnsharpMask(radius=1.1 * max(k, 1) * 0.6, percent=55, threshold=2))
            a = np.asarray(im, np.float32)[..., None] / 255.0
            rgb = OSCURO + (CLARO - OSCURO) * (a ** 1.05)
            self.cache[clave] = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
        return self.cache[clave]

    # ---------- texto ----------
    def bloque_estrofa(self, ie):
        clave = ("est", ie)
        if clave in self.cache:
            return self.cache[clave]
        S = self.S
        x0, x1 = int(840 * S), int(1840 * S)
        ancho, alto = x1 - x0, int(900 * S)
        lineas = [(e["n"], l, j > 0) for e in self.est[ie] for j, l in enumerate(e["lineas"])]
        tam = int(44 * S)
        while True:
            f = ImageFont.truetype(FUENTE, tam)
            paso = int(tam * 1.42)
            anch = max(f.getlength(l) + (56 * S if c else 0) for _, l, c in lineas)
            if (anch <= ancho and paso * len(lineas) <= alto) or tam <= 18 * S:
                break
            tam -= 1
        y = (self.H - paso * len(lineas)) // 2
        items = []
        for n, l, cont in lineas:
            sangria = int(56 * S) if cont else 0
            w = int(f.getlength(l)) + 4; h = paso
            m = Image.new("L", (w, h), 0); d = ImageDraw.Draw(m)
            d.text((0, int(tam * 0.18)), l, font=f, fill=255)
            rojo = Image.new("L", (w, h), 0)
            mm = REFRAN.search(l)
            if mm:
                xa = f.getlength(l[:mm.start()])
                ImageDraw.Draw(rojo).text((xa, int(tam * 0.18)), l[mm.start():mm.end()], font=f, fill=255)
            items.append(dict(n=n, x=x0 + sangria, y=y, m=np.asarray(m, np.float32)[..., None] / 255.0,
                              r=np.asarray(rojo, np.float32)[..., None] / 255.0))
            y += paso
        self.cache[clave] = items
        return items

    # ---------- cuadro ----------
    def cuadro(self, t):
        S = self.S
        fr = self.fondo.copy()
        prim = self.enun[0]["ini"]
        if t < prim - 0.6:
            self._titulo(fr, t, prim)
        else:
            a_ent = suave((t - (prim - 1.4)) / 1.2)
            a_sal = 1.0 - suave((t - (self.dur_voz - 1.0)) / 1.6)
            if a_ent * a_sal > 0.001:
                self._ventana(fr, t, a_ent * a_sal)
                if self.diseno == "completa":
                    self._subtitulos(fr, t, a_ent * a_sal)
                else:
                    self._versos(fr, t, a_ent * a_sal)
            if t > self.dur_voz - 1.0:
                self._final(fr, t)
        self._polvo(fr, t)
        fr *= self.vineta
        fr += self.grano[int(t * GRANO_HZ) % len(self.grano)]
        return np.clip(fr, 0, 255).astype(np.uint8)

    def _alto_fuente(self, nombre):
        """Alto de trabajo de la lámina: el de su recorte de títeres (2x) o el doble del jpg."""
        m = self.animadas.get(nombre)
        if m:
            return m["alto"]
        clave = ("alto", nombre)
        if clave not in self.cache:
            self.cache[clave] = 2 * Image.open(self.libro / "fuente/ilustraciones" / f"{nombre}.jpg").height
        return self.cache[clave]

    def _encuadre_completo(self, nombre, t, t0, t1, idx):
        """Lámina a pantalla completa: recorte 16:9 que baja (o sube) despacio por la lámina,
        centrado en lo que se mueve si la lámina tiene títeres. Si la escena pide
        «profundidad», cada plano lleva su propio recorte (paralaje)."""
        w, h = self.W, self.H
        z_ref = 0.0
        for r in self.refranes:
            if r - 0.2 <= t <= r + 2.2:
                z_ref = max(z_ref, 0.035 * math.sin(math.pi * suave((t - r + 0.2) / 2.4)))
        u = suave((t - t0) / max(t1 - t0, 1e-3))
        z = 1.02 + 0.06 * u + z_ref
        alto = self._alto_fuente(nombre)
        im = self.lamina(nombre, alto, t)
        caja = self._caja(nombre, im, u, idx, z)
        pl = self._planos(nombre, im.size)
        if pl is None:
            return np.asarray(im.resize((w, h), Image.BICUBIC, box=caja), np.float32)
        return self._paralaje(nombre, im, pl, u, idx, z, caja)

    def _caja(self, nombre, im, u, idx, z, esc=1.0, amp=1.0):
        """Caja de recorte en la lámina. esc agranda el zoom y amp el recorrido respecto del
        paneo a mitad de camino (u = 0.5): así se separan los planos sin cambiar el encuadre medio."""
        w, h = self.W, self.H
        bx0, by0, bx1, by1 = [v * im.width if i % 2 == 0 else v * im.height for i, v in enumerate(self._contenido(nombre))]
        bw, bh = bx1 - bx0, by1 - by0
        cw = bw / z; ch = cw * h / w
        if ch > bh:                             # lámina apaisada: se ajusta por alto
            ch = bh / z; cw = ch * w / h
        m = self.animadas.get(nombre)
        if m:
            k = im.height / m["alto"]
            fy0, fy1 = m["recuadro"][1] * k, m["recuadro"][3] * k
            fx = (m["recuadro"][0] + m["recuadro"][2]) / 2 * k
        else:
            fy0, fy1, fx = 0.12 * im.height, 0.88 * im.height, im.width / 2
        if fy1 - fy0 > ch:
            a, b = fy0 + ch / 2, fy1 - ch / 2
        else:
            mid = (fy0 + fy1) / 2; a, b = mid - 0.03 * im.height, mid + 0.03 * im.height
        if idx % 2:
            a, b = b, a
        signo = 1 if idx % 4 < 2 else -1
        def centro(uu):
            cy = a + (b - a) * uu
            cx = im.width / 2 + (fx - im.width / 2) * 0.6 + (0.5 - uu) * 0.04 * im.width * signo
            return cx, cy
        cx, cy = centro(u)
        if amp != 1.0:
            mx, my = centro(0.5)
            cx, cy = mx + (cx - mx) * amp, my + (cy - my) * amp
        cw, ch = cw / esc, ch / esc
        cx = min(max(cx, bx0 + cw / 2), bx1 - cw / 2); cy = min(max(cy, by0 + ch / 2), by1 - ch / 2)
        return (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)

    def _planos(self, nombre, tam):
        """Planos de profundidad (de herramientas/profundidad) si la escena los pide y están hechos."""
        clave = ("planos", nombre, tam)
        if clave not in self.cache:
            self.cache[clave] = None
            esc = Path(__file__).resolve().parent.parent / "libros" / self.libro.name / "escenas" / f"{nombre}.json"
            pide = json.loads(esc.read_text(encoding="utf-8")).get("profundidad") if esc.exists() else None
            d = self.libro / "profundidad" / nombre
            if pide and (d / "planos.json").exists():
                info = json.loads((d / "planos.json").read_text())
                n = pide.get("planos", 3)
                if info["planos"] != n:
                    print(f"[animar] {nombre}: la escena pide {n} planos y hay {info['planos']}; "
                          f"correr python -m profundidad {self.libro.name}", file=sys.stderr)
                else:
                    W, H = tam
                    mas = [np.asarray(Image.open(d / f"plano_{k}.png").convert("L").resize(tam, Image.BILINEAR),
                                      np.float32)[..., None] / 255 for k in range(1, n)]
                    g = np.asarray(Image.open(d / "relleno.png").convert("L").resize(tam, Image.LANCZOS), np.float32)
                    lo, hi = self._niveles(nombre)
                    a = np.clip((g - lo) / (hi - lo), 0, 1)[..., None]
                    rel = OSCURO + (CLARO - OSCURO) * (a ** 1.05)
                    tapa = np.clip(2.0 * sum(mas), 0, 1)
                    self.cache[clave] = dict(n=n, fuerza=float(pide.get("fuerza", 0.5)), mas=mas, rel=rel, tapa=tapa)
        return self.cache[clave]

    def _paralaje(self, nombre, im, pl, u, idx, z, caja):
        """Fondo (con lo cercano quitado y rellenado) y encima cada plano con su recorte:
        los cercanos recorren y acercan más que los lejanos."""
        import cv2
        w, h = self.W, self.H
        def a_pantalla(arr, c):
            x0, y0, x1, y1 = c
            sx, sy = w / (x1 - x0), h / (y1 - y0)
            M = np.array([[sx, 0, -x0 * sx], [0, sy, -y0 * sy]], np.float32)
            return cv2.warpAffine(arr, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        g = np.asarray(im, np.float32)
        n, F = pl["n"], pl["fuerza"]
        def caja_k(k):
            p = k / (n - 1) - 0.5                  # -0.5 el fondo ... +0.5 lo más cercano
            return self._caja(nombre, im, u, idx, z, esc=1 + F * p * 0.10 * (2 * u - 1), amp=1 + F * p * 1.2)
        fondo = g + (pl["rel"] - g) * pl["tapa"]
        out = a_pantalla(fondo, caja_k(0))
        for k in range(1, n):
            ck = caja_k(k)
            A = a_pantalla(pl["mas"][k - 1][..., 0], ck)[..., None]
            out += (a_pantalla(g, ck) - out) * A
        return out

    def _contenido(self, nombre):
        """Caja del grabado dentro del escaneo (sin el margen blanco del papel), en fracciones."""
        clave = ("contenido", nombre)
        if clave not in self.cache:
            g = np.asarray(Image.open(self.libro / "fuente/ilustraciones" / f"{nombre}.jpg").convert("L"), np.float32)
            def rango(perfil):
                idx = np.nonzero(perfil < 200)[0]
                if len(idx) == 0:
                    return 0.0, 1.0
                n = len(perfil); m = 0.025 * n
                return (idx[0] + m) / n, (idx[-1] + 1 - m) / n
            x0, x1 = rango(g.mean(axis=0)); y0, y1 = rango(g.mean(axis=1))
            self.cache[clave] = (x0, y0, x1, y1)
        return self.cache[clave]

    def _render_lamina(self, nombre, t, t0, t1, idx):
        if self.diseno == "completa":
            return self._encuadre_completo(nombre, t, t0, t1, idx)
        x, y, w, h = self.win
        z_ref = 0.0
        for r in self.refranes:
            if r - 0.2 <= t <= r + 2.2:
                z_ref = max(z_ref, 0.035 * math.sin(math.pi * suave((t - r + 0.2) / 2.4)))
        u = suave((t - t0) / max(t1 - t0, 1e-3))
        z = 1.03 + 0.09 * u + z_ref
        im = self.lamina(nombre, int(h * 1.3), t)
        sc = max(w / im.width, h / im.height)
        cw, ch = w / (sc * z), h / (sc * z)
        dirs = [(0.5, 0.35, 0.5, 0.6), (0.4, 0.5, 0.6, 0.45), (0.6, 0.6, 0.45, 0.4), (0.5, 0.65, 0.5, 0.4)]
        ax, ay, bx, by = dirs[idx % len(dirs)]
        cx = (ax + (bx - ax) * u) * im.width; cy = (ay + (by - ay) * u) * im.height
        cx = min(max(cx, cw / 2), im.width - cw / 2); cy = min(max(cy, ch / 2), im.height - ch / 2)
        caja = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
        return np.asarray(im.resize((w, h), Image.BICUBIC, box=caja), np.float32)

    def _ventana(self, fr, t, alfa):
        x, y, w, h = self.win
        capa, peso = np.zeros((h, w, 3), np.float32), 0.0
        X = 1.4
        for i, (t0, nom, t1) in enumerate(self.tramos):
            if t0 - X / 2 <= t <= t1 + X / 2:
                a = suave((t - (t0 - X / 2)) / X) if i > 0 else 1.0
                if i + 1 < len(self.tramos):
                    a *= 1.0 - suave((t - (t1 - X / 2)) / X)
                if a > 0.001:
                    capa += a * self._render_lamina(nom, t, t0, t1, i); peso += a
        if peso <= 0:
            return
        capa /= max(peso, 1.0) if peso > 1 else 1.0
        parp = 1.0 + 0.022 * math.sin(6.28 * 1.3 * t) + 0.013 * math.sin(6.28 * 3.1 * t + 1.7) + 0.008 * math.sin(6.28 * 7.3 * t)
        capa *= parp
        n1, n2 = self.niebla
        ox = int((t * 9 * self.S) % (n1.shape[1] - w)); oy = int((math.sin(t * 0.05) * 0.5 + 0.5) * (n1.shape[0] - h))
        ox2 = int((n2.shape[1] - w) * (0.5 + 0.5 * math.sin(t * 0.031))); oy2 = int((t * 4 * self.S) % (n2.shape[0] - h))
        nb = 0.6 * n1[oy:oy + h, ox:ox + w] + 0.4 * n2[oy2:oy2 + h, ox2:ox2 + w]
        nb = np.clip((nb - 0.45) * 2.2, 0, 1)[..., None] * 0.16
        capa = capa + (np.array([150, 140, 125], np.float32) - capa) * nb
        if self.diseno == "completa":
            capa *= self.banda
        m = self.mask_win * alfa
        reg = fr[y:y + h, x:x + w]
        reg += (capa - reg) * m

    def _versos(self, fr, t, alfa):
        for ie, est in enumerate(self.est):
            t_ini = est[0]["ini"] - 0.25
            t_fin = (self.est[ie + 1][0]["ini"] - 0.9) if ie + 1 < len(self.est) else self.dur_voz - 1.2
            if not (t_ini - 0.1 <= t <= t_fin + 0.9):
                continue
            a_est = 1.0 - suave((t - t_fin) / 0.8)
            fin_n = {e["n"]: (e["ini"], e["fin"]) for e in est}
            for it in self.bloque_estrofa(ie):
                ini, fin = fin_n[it["n"]]
                a = suave((t - (ini - 0.15)) / 0.55) * a_est * alfa
                if a <= 0.002:
                    continue
                vivo = 1.0 - suave((t - (fin + 0.2)) / 0.9)
                col = C_TENUE + (C_VIVO - C_TENUE) * vivo
                h, w = it["m"].shape[:2]
                x, y = it["x"], it["y"]
                h = min(h, fr.shape[0] - y); w = min(w, fr.shape[1] - x)
                m, r = it["m"][:h, :w], it["r"][:h, :w]
                c_r = C_TENUE * 0.6 + (C_ROJO - C_TENUE * 0.6) * (0.55 + 0.45 * vivo)
                color = col * (1 - r) + c_r * r
                reg = fr[y:y + h, x:x + w]
                reg += (color - reg) * (m * a)

    def bloque_enunciado(self, n, j=None):
        """Versos de un enunciado, centrados abajo (diseño a pantalla completa). Con j, solo
        el verso j, más chico y pegado al borde (texto mínimo)."""
        clave = ("sub", n, j)
        if clave in self.cache:
            return self.cache[clave]
        S = self.S
        e = next(x for x in self.enun if x["n"] == n)
        if j is not None:
            e = dict(e, lineas=[e["lineas"][j]])
        ancho = int(1640 * S)
        tam = int((36 if j is not None else 46) * S)
        while True:
            f = ImageFont.truetype(FUENTE, tam)
            if max(f.getlength(l) for l in e["lineas"]) <= ancho or tam <= 22 * S:
                break
            tam -= 1
        paso = int(tam * 1.38)
        y = self.H - int((48 if j is not None else 64) * S) - paso * len(e["lineas"])
        items = []
        for l in e["lineas"]:
            w = int(f.getlength(l)) + 8; h = paso
            m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).text((4, int(tam * 0.16)), l, font=f, fill=255)
            rojo = Image.new("L", (w, h), 0)
            mm = REFRAN.search(l)
            if mm:
                xa = f.getlength(l[:mm.start()])
                ImageDraw.Draw(rojo).text((4 + xa, int(tam * 0.16)), l[mm.start():mm.end()], font=f, fill=255)
            mm_ = np.asarray(m, np.float32)[..., None] / 255.0
            sombra = np.asarray(m.filter(ImageFilter.GaussianBlur(3 * S)), np.float32)[..., None] / 255.0
            items.append(dict(x=(self.W - w) // 2, y=y, m=mm_, s=np.clip(sombra * 1.6, 0, 1),
                              r=np.asarray(rojo, np.float32)[..., None] / 255.0))
            y += paso
        self.cache[clave] = items
        return items

    def _subtitulos(self, fr, t, alfa):
        """El enunciado que se dice (y el anterior, mientras se desvanece), abajo y centrado.
        Con texto mínimo: solo el verso que suena, mientras suena."""
        if self.texto == "minimo":
            return self._subtitulo_minimo(fr, t, alfa)
        for i, e in enumerate(self.enun):
            sig = self.enun[i + 1]["ini"] if i + 1 < len(self.enun) else self.dur_voz - 0.6
            ini = e["ini"] - 0.2
            fin = min(sig - 0.15, e["fin"] + 3.0) if i + 1 < len(self.enun) else sig
            if not (ini - 0.1 <= t <= fin + 0.5):
                continue
            a = suave((t - ini) / 0.35) * (1.0 - suave((t - fin) / 0.4)) * alfa
            if a <= 0.002:
                continue
            for it in self.bloque_enunciado(e["n"]):
                h, w = it["m"].shape[:2]
                x, y = it["x"], it["y"]
                h = min(h, fr.shape[0] - y); w = min(w, fr.shape[1] - x)
                m, r, sh = it["m"][:h, :w], it["r"][:h, :w], it["s"][:h, :w]
                reg = fr[y:y + h, x:x + w]
                reg *= 1.0 - sh * (0.55 * a)
                color = C_VIVO * (1 - r) + C_ROJO * r
                reg += (color - reg) * (m * a)

    def _subtitulo_minimo(self, fr, t, alfa):
        for e in self.enun:
            if not (e["ini"] - 0.15 <= t <= e["fin"] + 0.35):
                continue
            # reparte el tiempo del enunciado entre sus versos según su largo
            largos = np.cumsum([len(l) for l in e["lineas"]], dtype=np.float64)
            cortes = e["ini"] + (e["fin"] - e["ini"]) * np.concatenate([[0], largos / largos[-1]])
            for j in range(len(e["lineas"])):
                ini, fin = cortes[j] - 0.15, cortes[j + 1] + (0.35 if j == len(e["lineas"]) - 1 else 0.0)
                if not (ini <= t <= fin + 0.2):
                    continue
                a = suave((t - ini) / 0.2) * (1.0 - suave((t - fin) / 0.2)) * alfa
                if a <= 0.002:
                    continue
                for it in self.bloque_enunciado(e["n"], j):
                    h, w = it["m"].shape[:2]
                    x, y = it["x"], it["y"]
                    h = min(h, fr.shape[0] - y); w = min(w, fr.shape[1] - x)
                    m, r, sh = it["m"][:h, :w], it["r"][:h, :w], it["s"][:h, :w]
                    reg = fr[y:y + h, x:x + w]
                    reg *= 1.0 - sh * (0.6 * a)
                    color = C_VIVO * (1 - r) + C_ROJO * r
                    reg += (color - reg) * (m * a)

    def _texto_centrado(self, fr, txt, y, tam, color, a, fuente=FUENTE):
        if a <= 0.002:
            return
        clave = ("t", txt, tam, fuente)
        if clave not in self.cache:
            f = ImageFont.truetype(fuente, tam)
            w = int(f.getlength(txt)) + 6; h = int(tam * 1.4)
            m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).text((3, int(tam * 0.15)), txt, font=f, fill=255)
            self.cache[clave] = np.asarray(m, np.float32)[..., None] / 255.0
        m = self.cache[clave]; h, w = m.shape[:2]
        x = (self.W - w) // 2
        reg = fr[y:y + h, x:x + w]
        reg += (np.asarray(color, np.float32) - reg) * (m * a)

    def _vineta_central(self, fr, nombre, cy, alto, a):
        if a <= 0.002:
            return
        im = self.lamina(nombre, alto)
        arr = np.asarray(im, np.float32); h, w = arr.shape[:2]
        x, y = (self.W - w) // 2, cy - h // 2
        clave = ("m", nombre, alto)
        if clave not in self.cache:
            g = np.asarray(Image.open(self.libro / "fuente/ilustraciones" / f"{nombre}.jpg").convert("L").resize((w, h)), np.float32)
            mm = np.clip((250 - g) / 40.0, 0, 1)   # el blanco del papel se vuelve transparente
            mm = np.asarray(Image.fromarray((mm * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3 * self.S)), np.float32)
            self.cache[clave] = mm[..., None] / 255.0
        reg = fr[y:y + h, x:x + w]
        reg += (arr - reg) * (self.cache[clave] * a)

    def _titulo(self, fr, t, prim):
        S = self.S
        a = suave((t - 0.3) / 1.6) * (1.0 - suave((t - (prim - 2.0)) / 1.4))
        self._vineta_central(fr, "i002", int(330 * S), int(470 * S), a)
        self._texto_centrado(fr, "EL CUERVO", int(600 * S), int(104 * S), C_VIVO, a)
        a2 = suave((t - 1.6) / 1.4) * (1.0 - suave((t - (prim - 2.0)) / 1.4))
        self._texto_centrado(fr, "Edgar Allan Poe", int(760 * S), int(46 * S), C_VIVO, a2, FUENTE_IT)
        self._texto_centrado(fr, "traducción de Juan Antonio Pérez Bonalde  ·  láminas hechas con IA al estilo de Gustave Doré", int(840 * S), int(30 * S), C_TENUE, a2)

    def _final(self, fr, t):
        S = self.S
        t0 = self.dur_voz - 0.2
        a = suave((t - t0) / 1.6) * (1.0 - suave((t - (self.dur - 1.3)) / 1.2))
        self._vineta_central(fr, "i026", int(380 * S), int(520 * S), a)
        self._texto_centrado(fr, "FIN", int(680 * S), int(72 * S), C_VIVO, a)
        a2 = suave((t - t0 - 1.0) / 1.2) * (1.0 - suave((t - (self.dur - 1.3)) / 1.2))
        self._texto_centrado(fr, "«El cuervo» (1845), de Edgar Allan Poe  ·  traducción de Juan Antonio Pérez Bonalde (1887)", int(800 * S), int(28 * S), C_TENUE, a2)
        self._texto_centrado(fr, "Láminas generadas con IA al estilo de Gustave Doré  ·  viñetas de Doré (1884)  ·  narración con voz sintética", int(850 * S), int(28 * S), C_TENUE, a2)

    def _polvo(self, fr, t):
        p, S = self.polvo, self.S
        xs = ((p["x"] + p["vx"] * t + 0.01 * np.sin(p["f"] * t + p["ph"])) % 1.0) * self.W
        ys = ((p["y"] + p["vy"] * t) % 1.0) * self.H
        for x, y, r, a in zip(xs, ys, p["r"] * S * 1.6, p["a"]):
            x0, x1 = int(max(x - 2 * r, 0)), int(min(x + 2 * r + 1, self.W))
            y0, y1 = int(max(y - 2 * r, 0)), int(min(y + 2 * r + 1, self.H))
            if x1 <= x0 or y1 <= y0:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1]
            g = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * r * r))[..., None] * a
            fr[y0:y1, x0:x1] += (np.array([230, 215, 185], np.float32) - fr[y0:y1, x0:x1]) * g.astype(np.float32)


# ---------- render por tramos ----------
ESC = None


def _init(libro, S, fps, diseno="completa", texto="minimo"):
    global ESC
    ESC = Escena(libro, S, fps, diseno, texto)


def _tramo(args):
    f0, f1, salida, crf, preset = args
    W, H, fps = ESC.W, ESC.H, ESC.fps
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps),
           "-i", "-", "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-threads", "1", "-pix_fmt", "yuv420p", salida + ".tmp.mp4"]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(f0, f1):
        p.stdin.write(ESC.cuadro(f / fps).tobytes())
    p.stdin.close(); p.wait()
    if p.returncode == 0:
        os.replace(salida + ".tmp.mp4", salida)      # solo queda con su nombre si se terminó
    return salida, p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--libro", required=True)
    ap.add_argument("--calidad", choices=list(CALIDADES), default="borrador")
    ap.add_argument("--procesos", type=int, default=4)
    ap.add_argument("--solo", help="tiempos en s separados por coma: guarda PNG en vez de video")
    ap.add_argument("--png", default="muestras")
    ap.add_argument("--tramo", help="inicio,fin en s: renderiza solo ese tramo (pruebas)")
    ap.add_argument("--reanudar", action="store_true",
                    help="tramos cortos que se conservan: si se interrumpe, repetir el comando sigue donde iba "
                         "(solo si no cambiaron láminas ni escenas)")
    ap.add_argument("--diseno", choices=["completa", "ventana"], default="completa",
                    help="completa: lámina a pantalla completa y versos abajo; ventana: diseño anterior")
    ap.add_argument("--texto", choices=["minimo", "completo"], default="minimo",
                    help="minimo: solo el verso que suena, chico y abajo; completo: el enunciado entero")
    a = ap.parse_args()
    S, fps, crf, preset = CALIDADES[a.calidad]
    libro = Path(a.libro)
    if a.solo:
        _init(libro, S, fps, a.diseno, a.texto)
        out = libro / "render" / a.png; out.mkdir(parents=True, exist_ok=True)
        for s in a.solo.split(","):
            Image.fromarray(ESC.cuadro(float(s))).save(out / f"t{float(s):07.2f}.png")
        print("muestras en", out); return
    esc = Escena(libro, S, fps, a.diseno, a.texto)
    dest = libro / "render" / ("borrador" if a.calidad == "borrador" else "final")
    partes_dir = dest / "partes"; partes_dir.mkdir(parents=True, exist_ok=True)
    n = esc.nfr; k = max(1, a.procesos * 3)
    f_ini = 0
    if a.tramo:
        t_a, t_b = map(float, a.tramo.split(","))
        f_ini, n = int(round(t_a * fps)), int(round((t_b - t_a) * fps))
        k = max(1, min(k, n // 6))
        partes_dir = dest / f"partes_{t_a:g}_{t_b:g}"; partes_dir.mkdir(parents=True, exist_ok=True)
    if a.reanudar:
        k = max(k, n // (10 * fps))
        firma = hashlib.sha1((libro / "guion.json").read_bytes() + f"{a.calidad}{a.diseno}{a.texto}{f_ini}{n}{k}".encode()).hexdigest()[:10]
        partes_dir = dest / f"partes_r_{firma}"; partes_dir.mkdir(parents=True, exist_ok=True)
    cortes = [f_ini + round(i * n / k) for i in range(k + 1)]
    trabajos = [(cortes[i], cortes[i + 1], str(partes_dir / f"p{i:03d}.mp4"), crf, preset) for i in range(k)]
    todos = trabajos
    if a.reanudar:
        trabajos = [t for t in todos if not Path(t[2]).exists()]
        print(f"reanudar: {len(todos) - len(trabajos)} de {len(todos)} tramos ya estaban", flush=True)
    print(f"{a.calidad}: {esc.W}x{esc.H} @ {fps} fps, {n} cuadros, {esc.dur:.1f} s, {k} tramos", flush=True)
    with Pool(a.procesos, initializer=_init, initargs=(libro, S, fps, a.diseno, a.texto)) as pool:
        for i, (sal, rc) in enumerate(pool.imap_unordered(_tramo, trabajos), 1):
            print(f"tramo {i}/{len(trabajos)} {Path(sal).name} rc={rc}", flush=True)
            if rc != 0:
                sys.exit(f"falló {sal}")
    lista = partes_dir / "lista.txt"
    lista.write_text("".join(f"file '{Path(t[2]).name}'\n" for t in todos))
    salida = dest / ("video_sin_audio.mp4" if not a.tramo else f"tramo_{t_a:g}_{t_b:g}_sin_audio.mp4")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy", str(salida)], check=True)
    print("listo:", salida)


if __name__ == "__main__":
    main()
