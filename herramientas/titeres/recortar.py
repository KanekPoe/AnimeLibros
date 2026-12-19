#!/usr/bin/env python3
"""Recorta una lámina en piezas de títere a partir de su escena JSON.

Trabaja a `escala` × la resolución de la lámina (Lanczos + enfoque suave, como
animar.py, para no perder el rayado del grabado) y escribe en
<libro>/titeres/<lamina>/:
  base.png              lámina completa; los huecos de las piezas que se mueven mucho
                        se rellenan (inpainting) para que no se vea doble al girar
  pieza_<n>.png         cada pieza con canal alfa (borde suavizado)
  parpado_<n>.png       párpado: piel tomada de justo encima del ojo + línea del párpado
  polilla.png, brillo.png, halo.png
  manifiesto.json       posiciones (px a escala), pivotes, jerarquía y envolvente de la voz

Uso:  python recortar.py --libro <libro> --escena libros/el_cuervo/escenas/i003.json
"""
import argparse, json, re
from pathlib import Path
import numpy as np
import cv2
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter


def poli_mascara(size, pts, k, pluma):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon([(x * k, y * k) for x, y in pts], fill=255)
    return m.filter(ImageFilter.GaussianBlur(pluma)) if pluma else m


def rgba(gris, alfa):
    g = np.asarray(gris, np.uint8)
    return Image.fromarray(np.dstack([g, g, g, np.asarray(alfa, np.uint8)]), "RGBA")


def recorte(im, caja):
    x0, y0, x1, y1 = [int(round(v)) for v in caja]
    return im.crop((x0, y0, x1, y1)), (x0, y0, x1, y1)


def caja_poli(pts, k, margen=3):
    xs = [p[0] * k for p in pts]; ys = [p[1] * k for p in pts]
    return (min(xs) - margen, min(ys) - margen, max(xs) + margen, max(ys) + margen)


def envolvente(libro, escena, fps):
    """Apertura de boca 0..1 por cuadro durante los enunciados indicados (RMS suavizado de la voz)."""
    g = json.loads((libro / "guion.json").read_text(encoding="utf-8"))
    voz, sr = sf.read(libro / "audio/voz/narracion.wav")
    t0, t1 = escena["tramo"]; n = int(round((t1 - t0) * fps))
    habla = [e for e in g["enunciados"] if e["n"] in escena["movimientos"]["boca"]["enunciados"]]
    out = np.zeros(n)
    win = int(sr * 0.045)
    for f in range(n):
        t = t0 + f / fps
        if not any(e["ini"] <= t <= e["fin"] for e in habla):
            continue
        i = int(t * sr); seg = voz[max(0, i - win // 2): i + win // 2]
        out[f] = np.sqrt(np.mean(seg ** 2)) if len(seg) else 0
    if out.max() > 0:
        out = np.clip(out / np.percentile(out[out > 0], 90), 0, 1) ** 0.7
    # suavizado ligero para que la boca no tiemble cuadro a cuadro
    out = np.convolve(out, [0.25, 0.5, 0.25], mode="same")
    return [round(float(v), 3) for v in out]


def golpes(libro, escena):
    """Mismos instantes que mezcla.py usa para los golpes en la puerta."""
    g = json.loads((libro / "guion.json").read_text(encoding="utf-8"))
    ts = []
    for e in g["enunciados"]:
        if re.search(r"puerta oí llamar|a tocar\W*$|llamar de nuevo", e["voz"]):
            ts += [e["fin"] + 0.08 + dt for dt in (0.0, 0.32, 0.62)]
    t0, t1 = escena["tramo"]
    return [round(t - t0, 3) for t in ts if t0 - 1 <= t <= t1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--libro", required=True)
    ap.add_argument("--escena", required=True)
    ap.add_argument("--fps", type=int, default=24)
    a = ap.parse_args()
    libro = Path(a.libro); esc = json.loads(Path(a.escena).read_text(encoding="utf-8"))
    k = esc["escala"]; nombre = esc["lamina"]
    out = libro / "titeres" / nombre; out.mkdir(parents=True, exist_ok=True)

    src = Image.open(libro / "fuente/ilustraciones" / f"{nombre}.jpg").convert("L")
    W, H = src.width * k, src.height * k
    im = src.resize((W, H), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=2))
    arr = np.asarray(im)
    pluma = 0.8 * k
    man = dict(lamina=nombre, escala=k, ancho=W, alto=H, fps=a.fps, tramo=esc["tramo"], semilla=esc.get("semilla", 1),
               movimientos=esc["movimientos"], piezas={}, parpados={})

    # textura "boca": el rayado más oscuro de la zona del pelo, para el interior de la boca
    oscuro = np.clip(arr.astype(np.float32) * 0.45, 0, 255).astype(np.uint8)

    # 1. huecos en la base (inpainting) para las piezas con hueco=true
    base = arr.copy()
    hueco = np.zeros((H, W), np.uint8)
    for n, p in esc["piezas"].items():
        if p["hueco"] is True:
            m = np.asarray(poli_mascara((W, H), p["poligono"], k, 0))
            hueco |= cv2.dilate(m, np.ones((3 * k, 3 * k), np.uint8))
    if hueco.any():
        base = cv2.inpaint(base, hueco, 6 * k, cv2.INPAINT_TELEA)
        # el inpainting deja la zona lisa: se le devuelve grano del grabado tomado de alrededor
        tex = arr.astype(np.float32) - cv2.GaussianBlur(arr, (0, 0), 2.0 * k).astype(np.float32)
        tex = np.roll(tex, (9 * k, -11 * k), (0, 1))
        base = np.where(hueco > 0, np.clip(base + tex * 0.9, 0, 255), base).astype(np.uint8)
    Image.fromarray(base).convert("RGB").save(out / "base.png")

    # 2. piezas
    for n, p in esc["piezas"].items():
        alfa = poli_mascara((W, H), p["poligono"], k, pluma)
        gris = Image.fromarray(arr)
        if p["hueco"] == "boca":
            pass
        # la pieza padre de una mandíbula lleva la boca oscura bajo la mandíbula
        hijos_boca = [q for q in esc["piezas"].values() if q.get("padre") == n and q["hueco"] == "boca"]
        if hijos_boca:
            g = np.asarray(gris).copy()
            for q in hijos_boca:
                mq = np.asarray(poli_mascara((W, H), q["poligono"], k, pluma)).astype(np.float32) / 255
                g = (g * (1 - mq) + oscuro * mq).astype(np.uint8)
            gris = Image.fromarray(g)
        caja = caja_poli(p["poligono"], k)
        g_c, c = recorte(gris, caja); a_c, _ = recorte(alfa, caja)
        rgba(g_c, a_c).save(out / f"pieza_{n}.png")
        man["piezas"][n] = dict(caja=c, pivote=[p["pivote"][0] * k, p["pivote"][1] * k], padre=p["padre"], z=p["z"])

    # 3. párpados: piel de justo encima del ojo, recortada en elipse, con la línea del párpado abajo
    for n, pp in esc["parpados"].items():
        cx, cy = pp["centro"][0] * k, pp["centro"][1] * k
        rx, ry = pp["radios"][0] * k, pp["radios"][1] * k
        x0, y0, x1, y1 = int(cx - rx - 2), int(cy - ry - 2), int(cx + rx + 2), int(cy + ry + 2)
        dy = int(2 * ry + 2)
        piel = arr[y0 - dy:y1 - dy, x0:x1].astype(np.float32)
        piel = np.clip(piel * 1.06 + 6, 0, 255)
        h, w = piel.shape
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).ellipse([2, 2, w - 3, h - 3], fill=255)
        m = m.filter(ImageFilter.GaussianBlur(0.7 * k))
        linea = Image.new("L", (w, h), 0)
        ImageDraw.Draw(linea).arc([2, -h // 2, w - 3, h - 2], 20, 160, fill=255, width=max(1, k))
        li = np.asarray(linea, np.float32) / 255
        piel = piel * (1 - li * 0.75)
        rgba(Image.fromarray(piel.astype(np.uint8)), m).save(out / f"parpado_{n}.png")
        man["parpados"][n] = dict(caja=[x0, y0, x1, y1], pieza=pp["pieza"])

    # 4. lámpara: zonas que brillan + halo
    L = esc["lampara"]
    br = Image.new("L", (W, H), 0); d = ImageDraw.Draw(br)
    for x0, y0, x1, y1 in L["zonas"]:
        d.rectangle([x0 * k, y0 * k, x1 * k, y1 * k], fill=255)
    br = br.filter(ImageFilter.GaussianBlur(4 * k))
    # brilla más donde el grabado ya es claro (la luz sale de la pantalla y el tubo, no del contorno)
    luz = np.asarray(br, np.float32) * np.clip((arr.astype(np.float32) - 120) / 100, 0, 1)
    rgba(Image.new("L", (W, H), 255), Image.fromarray(luz.astype(np.uint8))).save(out / "brillo.png")
    hx, hy, hr = L["halo"][0] * k, L["halo"][1] * k, L["halo"][2] * k
    yy, xx = np.mgrid[0:H, 0:W]
    halo = np.clip(1 - np.hypot(xx - hx, (yy - hy) * 1.15) / hr, 0, 1) ** 2 * 255
    rgba(Image.new("L", (W, H), 255), Image.fromarray(halo.astype(np.uint8))).save(out / "halo.png")
    man["lampara"] = dict(halo=[hx, hy, hr])

    # 5. polilla: dos alas con rayado, pequeña y oscura como un trazo del grabado
    P = esc["polilla"]; t = int(P["tam"] * k * 4)
    pol = Image.new("L", (t, t), 0); d = ImageDraw.Draw(pol)
    d.ellipse([t * 0.05, t * 0.25, t * 0.5, t * 0.75], fill=255); d.ellipse([t * 0.5, t * 0.25, t * 0.95, t * 0.75], fill=255)
    d.rectangle([t * 0.46, t * 0.2, t * 0.54, t * 0.85], fill=255)
    pol = pol.filter(ImageFilter.GaussianBlur(t * 0.04))
    ray = np.zeros((t, t), np.float32) + 40
    ray[:, ::3] = 15
    rgba(Image.fromarray(ray.astype(np.uint8)), pol).save(out / "polilla.png")
    man["polilla"] = dict(centro=[P["centro"][0] * k, P["centro"][1] * k], radio=[P["radio"][0] * k, P["radio"][1] * k], tam=P["tam"] * k)

    man["boca"] = envolvente(libro, esc, a.fps)
    man["golpes"] = golpes(libro, esc)
    (out / "manifiesto.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"listo: {out}  ({len(man['piezas'])} piezas, {len(man['parpados'])} párpados, golpes en {man['golpes']})")


if __name__ == "__main__":
    main()
