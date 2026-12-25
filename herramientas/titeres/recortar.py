#!/usr/bin/env python3
"""Recorta una lámina en piezas de títere a partir de su escena JSON (ver LEEME.md).

Trabaja a `escala` × la resolución de la lámina (Lanczos + enfoque suave, para no perder
el rayado del grabado) y escribe en <libro>/titeres/<lamina>/:
  base.png          lámina completa; bajo las piezas con hueco=true el fondo se rellena
                    (inpainting + grano del grabado) para que no se vea doble al girar
  pieza_<n>.png     cada pieza con alfa (polígono, o caja + umbral de oscuridad)
  parpado_<n>.png   piel tomada de justo encima del ojo + línea del párpado
  luz_<i>.png       zonas que brillan (lámpara, vela, brasas, luna) y su halo
  volador_<tipo>.png  polilla / ave / murciélago, dibujados como trazo de grabado
  manifiesto.json   todo en px a escala + tramos de tiempo + eventos + envolventes de voz

Uso:  python recortar.py --libro <libro> --escena libros/el_cuervo/escenas/i003.json
"""
import argparse, json, re
from pathlib import Path
import numpy as np
import cv2
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter

REFRAN = re.compile(r"[Nn]unca (?:más|jamás)")
CRUCE = 0.75          # segundos extra a cada lado del tramo (fundido entre láminas en animar.py)


def poli_mascara(size, pts, k, pluma=0):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon([(x * k, y * k) for x, y in pts], fill=255)
    return m.filter(ImageFilter.GaussianBlur(pluma)) if pluma else m


def umbral_mascara(arr, caja, k, umbral, pluma):
    """Pieza oscura sobre fondo claro (p. ej. el cuervo): píxeles más oscuros que `umbral`
    dentro de la caja, la mancha conexa más grande, cerrada y suavizada."""
    x0, y0, x1, y1 = [int(v * k) for v in caja]
    sub = arr[y0:y1, x0:x1]
    m = (cv2.GaussianBlur(sub, (0, 0), 1.2 * k) < umbral).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3 * k, 3 * k), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n > 1:
        m = (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
    m = cv2.dilate(m, np.ones((k + 1, k + 1), np.uint8)) * 255
    full = np.zeros(arr.shape, np.uint8); full[y0:y1, x0:x1] = m
    im = Image.fromarray(full)
    return im.filter(ImageFilter.GaussianBlur(pluma)) if pluma else im


def rgba(gris, alfa):
    g = np.asarray(gris, np.uint8)
    return Image.fromarray(np.dstack([g, g, g, np.asarray(alfa, np.uint8)]), "RGBA")


def caja_de(alfa, margen=3):
    ys, xs = np.nonzero(np.asarray(alfa) > 8)
    return [int(xs.min()) - margen, int(ys.min()) - margen, int(xs.max()) + margen + 1, int(ys.max()) + margen + 1]


def tramos_de(g, lamina):
    """Intervalos (s) en que la lámina está en pantalla, como los calcula animar.py, con margen de fundido."""
    en = [e for e in g["enunciados"] if e["lineas"]]
    c, prev = [], None
    for e in en:
        if e["lamina"] != prev:
            c.append([e["ini"] - 0.35, e["lamina"]]); prev = e["lamina"]
    for i, x in enumerate(c):
        x.append(c[i + 1][0] if i + 1 < len(c) else en[-1]["fin"] + 1.2)
    return [[round(max(0, a - CRUCE), 3), round(b + CRUCE, 3)] for a, n, b in c if n == lamina]


def eventos(g, tramos):
    """Instantes (s, tiempo del video) de golpes en la puerta, refranes y enunciados, para reacciones."""
    golpes, refranes = [], []
    for e in g["enunciados"]:
        if re.search(r"puerta oí llamar|a tocar\W*$|llamar de nuevo", e["voz"]):
            golpes += [round(e["fin"] + 0.08 + dt, 3) for dt in (0.0, 0.32, 0.62)]
        if e["lineas"] and (e["voz"].startswith("Dijo el cuervo") or REFRAN.search(" ".join(e["lineas"][-1:]))):
            m = REFRAN.search(e["voz"])
            # el refrán está al final del enunciado: aprox. el último segundo y medio
            refranes.append([e.get("personaje_ini", round(max(e["ini"], e["fin"] - 1.5), 3)), e["fin"]])
    dentro = lambda t: any(a <= t <= b for a, b in tramos)
    return dict(golpes=[t for t in golpes if dentro(t)], refranes=[r for r in refranes if dentro(r[0])])


def envolvente(voz, sr, g, enunciados, tramos, fps, solo_refran=False):
    """Apertura de boca 0..1 por instante (s -> valor) durante los enunciados indicados."""
    habla = []
    for e in g["enunciados"]:
        if e["n"] in enunciados or (solo_refran and e["lineas"] and REFRAN.search(e["voz"])):
            a = max(e["ini"], e["fin"] - 1.5) if solo_refran else e["ini"]
            habla.append((a, e["fin"]))
    win = int(sr * 0.045)
    puntos = {}
    for a, b in tramos:
        for f in range(int(a * fps), int(b * fps) + 1):
            t = f / fps
            if any(x <= t <= y for x, y in habla):
                i = int(t * sr); seg = voz[max(0, i - win // 2): i + win // 2]
                if len(seg):
                    puntos[f] = float(np.sqrt(np.mean(seg ** 2)))
    if puntos:
        ref = np.percentile(list(puntos.values()), 90) or 1
        puntos = {f: round(min(v / ref, 1.0) ** 0.7, 3) for f, v in puntos.items()}
    return puntos


def volador(tipo, t):
    """Sprite de trazo oscuro con rayado, en vista desde arriba (alas abiertas)."""
    im = Image.new("L", (t, t), 0); d = ImageDraw.Draw(im)
    if tipo == "polilla":
        d.ellipse([t * .05, t * .25, t * .5, t * .75], fill=255); d.ellipse([t * .5, t * .25, t * .95, t * .75], fill=255)
        d.rectangle([t * .46, t * .2, t * .54, t * .85], fill=255)
    elif tipo == "murcielago":
        pts = [(.5, .35), (.62, .3), (.95, .2), (.85, .45), (.78, .4), (.7, .55), (.6, .5), (.5, .62),
               (.4, .5), (.3, .55), (.22, .4), (.15, .45), (.05, .2), (.38, .3)]
        d.polygon([(x * t, y * t) for x, y in pts], fill=255)
    else:  # ave (como las de Doré: dos arcos)
        d.polygon([(t * .5, t * .5), (t * .3, t * .35), (t * .02, t * .42), (t * .3, t * .43), (t * .5, t * .58),
                   (t * .7, t * .43), (t * .98, t * .42), (t * .7, t * .35)], fill=255)
    im = im.filter(ImageFilter.GaussianBlur(t * 0.025))
    ray = np.zeros((t, t), np.float32) + 34; ray[:, ::3] = 14
    return rgba(Image.fromarray(ray.astype(np.uint8)), im)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--libro", required=True)
    ap.add_argument("--escena", required=True)
    ap.add_argument("--fps", type=int, default=24)
    a = ap.parse_args()
    libro = Path(a.libro); esc = json.loads(Path(a.escena).read_text(encoding="utf-8"))
    k = esc.get("escala", 2); nombre = esc["lamina"]
    out = libro / "titeres" / nombre; out.mkdir(parents=True, exist_ok=True)
    g = json.loads((libro / "guion.json").read_text(encoding="utf-8"))
    tramos = esc.get("tramos") or tramos_de(g, nombre)

    src = Image.open(libro / "fuente/ilustraciones" / f"{nombre}.jpg").convert("L")
    W, H = src.width * k, src.height * k
    im = src.resize((W, H), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=2))
    arr = np.asarray(im)
    pluma = 0.8 * k
    man = dict(lamina=nombre, escala=k, ancho=W, alto=H, fps=a.fps, tramos=tramos, semilla=esc.get("semilla", 1),
               piezas={}, parpados={}, bocas={}, luces=[], voladores=[], **eventos(g, tramos))

    alfas = {}
    for n, p in esc.get("piezas", {}).items():
        if "poligono" in p:
            alfas[n] = poli_mascara((W, H), p["poligono"], k, pluma)
        else:
            alfas[n] = umbral_mascara(arr, p["caja"], k, p.get("umbral", 90), pluma)

    # 1. huecos rellenados en la base
    base = arr.copy()
    hueco = np.zeros((H, W), np.uint8)
    for n, p in esc.get("piezas", {}).items():
        if p.get("hueco") is True:
            m = (np.asarray(alfas[n]) > 20).astype(np.uint8) * 255
            hueco |= cv2.dilate(m, np.ones((3 * k, 3 * k), np.uint8))
    if hueco.any():
        base = cv2.inpaint(base, hueco, 6 * k, cv2.INPAINT_TELEA)
        tex = arr.astype(np.float32) - cv2.GaussianBlur(arr, (0, 0), 2.0 * k).astype(np.float32)
        tex = np.roll(tex, (9 * k, -11 * k), (0, 1))
        base = np.where(hueco > 0, np.clip(base + tex * 0.9, 0, 255), base).astype(np.uint8)
    Image.fromarray(base).save(out / "base.png")

    # 2. piezas (una pieza que tiene una mandíbula hija lleva pintada la boca oscura debajo)
    oscuro = np.clip(arr.astype(np.float32) * 0.45, 0, 255).astype(np.uint8)
    for n, p in esc.get("piezas", {}).items():
        gris = arr
        hijas = [q for q, d in esc["piezas"].items() if d.get("padre") == n and d.get("hueco") == "boca"]
        if hijas:
            gris = arr.astype(np.float32)
            for q in hijas:
                mq = np.asarray(alfas[q], np.float32) / 255
                gris = gris * (1 - mq) + oscuro * mq
            gris = gris.astype(np.uint8)
        c = caja_de(alfas[n])
        sub_g = Image.fromarray(gris).crop(c); sub_a = alfas[n].crop(c)
        rgba(sub_g, sub_a).save(out / f"pieza_{n}.png")
        piv = p.get("pivote") or [(c[0] + c[2]) / 2 / k, (c[1] + c[3]) / 2 / k]
        man["piezas"][n] = dict(caja=c, pivote=[piv[0] * k, piv[1] * k], padre=p.get("padre"), z=p.get("z", 1),
                                mov=p.get("mov", []))

    # 3. párpados
    for n, pp in esc.get("parpados", {}).items():
        cx, cy = pp["centro"][0] * k, pp["centro"][1] * k
        rx, ry = pp["radios"][0] * k, pp["radios"][1] * k
        x0, y0, x1, y1 = int(cx - rx - 2), int(cy - ry - 2), int(cx + rx + 2), int(cy + ry + 2)
        dy = int(2 * ry + 2)
        piel = np.clip(arr[y0 - dy:y1 - dy, x0:x1].astype(np.float32) * 1.06 + 6, 0, 255)
        h, w = piel.shape
        m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).ellipse([2, 2, w - 3, h - 3], fill=255)
        m = m.filter(ImageFilter.GaussianBlur(0.7 * k))
        linea = Image.new("L", (w, h), 0)
        ImageDraw.Draw(linea).arc([2, -h // 2, w - 3, h - 2], 20, 160, fill=255, width=max(1, k))
        piel = piel * (1 - np.asarray(linea, np.float32) / 255 * 0.75)
        rgba(Image.fromarray(piel.astype(np.uint8)), m).save(out / f"parpado_{n}.png")
        man["parpados"][n] = dict(caja=[x0, y0, x1, y1], pieza=pp["pieza"], intervalo=pp.get("intervalo", [2.2, 5.0]))

    # 4. bocas: envolvente de la voz
    if esc.get("bocas"):
        voz, sr = sf.read(libro / "audio/voz/narracion.wav")
        for n, b in esc["bocas"].items():
            env = envolvente(voz, sr, g, b.get("enunciados", []), tramos, a.fps, solo_refran=b.get("refranes", False))
            if b.get("metodo") == "rhubarb":
                # mismos momentos de habla, pero la apertura sale de las formas de boca de Rhubarb
                bj = libro / "audio/voz/boca.json"
                if not bj.exists():
                    import subprocess, sys
                    subprocess.run([sys.executable, "-m", "boca", str(libro)], check=True,
                                   cwd=Path(__file__).resolve().parent.parent)
                ap = json.loads(bj.read_text())["apertura"]
                env = {f: ap.get(str(f), 0.0) for f in env}
            man["bocas"][n] = dict(pieza=b["pieza"], abre_px=b["abre_px"] * k, grados=b.get("grados", 3),
                                   env={str(f): v for f, v in env.items()})

    # 5. luces: zonas que brillan donde el grabado ya es claro + halo radial
    yy, xx = np.mgrid[0:H, 0:W]
    for i, L in enumerate(esc.get("luces", [])):
        br = Image.new("L", (W, H), 0); d = ImageDraw.Draw(br)
        for x0, y0, x1, y1 in L.get("zonas", []):
            d.rectangle([x0 * k, y0 * k, x1 * k, y1 * k], fill=255)
        br = br.filter(ImageFilter.GaussianBlur(4 * k))
        claro = L.get("claro", 120)
        luz = np.asarray(br, np.float32) * np.clip((arr.astype(np.float32) - claro) / 100, 0, 1)
        if L.get("halo"):
            hx, hy, hr = [v * k for v in L["halo"]]
            luz = np.maximum(luz, np.clip(1 - np.hypot(xx - hx, (yy - hy) * 1.15) / hr, 0, 1) ** 2 * 255 * L.get("halo_peso", 0.3))
        luz = Image.fromarray(luz.astype(np.uint8))
        c = caja_de(luz, 2)
        rgba(Image.new("L", (c[2] - c[0], c[3] - c[1]), 255), luz.crop(c)).save(out / f"luz_{i}.png")
        man["luces"].append(dict(caja=c, tipo=L.get("tipo", "llama"), fuerza=L.get("fuerza", 0.2)))

    # 6. voladores
    for v in esc.get("voladores", []):
        t = int(v["tam"] * k * 4)
        f = out / f"volador_{v['tipo']}.png"
        volador(v["tipo"], t).save(f)
        d = dict(v); d["tam"] = v["tam"] * k
        for key in ("centro", "radio"):
            if key in d: d[key] = [x * k for x in d[key]]
        if "zona" in d: d["zona"] = [x * k for x in d["zona"]]
        man["voladores"].append(d)

    (out / "manifiesto.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{nombre}: {len(man['piezas'])} piezas, {len(man['parpados'])} párpados, {len(man['luces'])} luces, "
          f"{len(man['voladores'])} voladores; tramos {tramos}; golpes {len(man['golpes'])}, refranes {len(man['refranes'])}")


if __name__ == "__main__":
    main()
