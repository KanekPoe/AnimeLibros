#!/usr/bin/env python3
"""Paquete para YouTube: video + mezcla normalizada a −14 LUFS, capítulos,
subtítulos, descripción y miniatura.

Uso (T440s):  /mnt/contenido/anime_3412/venv/bin/python empaquetar.py --libro .../el_cuervo [--calidad final]
Escribe en <libro>/master/ y copia lo publicable a $ANIMALIBROS_DATOS/publicar/<slug>/.
"""
import argparse, json, re, shutil, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from rutas import PUBLICAR

FUENTE = "/usr/share/fonts/truetype/freefont/FreeSerif.ttf"
FUENTE_IT = "/usr/share/fonts/truetype/freefont/FreeSerifItalic.ttf"

# capítulos: (primera estrofa 0-based, nombre)
CAPITULOS = [(None, "Inicio"), (0, "I. Una visita a medianoche"), (4, "II. El eco de Leonora"),
             (6, "III. Entra el cuervo"), (11, "IV. El nepente"), (14, "V. ¡Nunca más!")]


def mmss(s):
    s = int(s); return f"{s // 60}:{s % 60:02d}"


def loudnorm(video, audio, salida, lufs=-14.0, tp=-1.5):
    f1 = f"loudnorm=I={lufs}:TP={tp}:LRA=11:print_format=json"
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(audio), "-af", f1, "-f", "null", "-"], capture_output=True, text=True)
    m = json.loads(r.stderr[r.stderr.rfind("{"):])
    f2 = (f"loudnorm=I={lufs}:TP={tp}:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-af", f2, "-ar", "48000", "-c:a", "aac", "-b:a", "256k", "-shortest",
                    "-movflags", "+faststart", str(salida)], check=True)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(salida), "-af", f1, "-f", "null", "-"], capture_output=True, text=True)
    return json.loads(r.stderr[r.stderr.rfind("{"):])


def miniatura(libro, salida):
    W, H = 1280, 720
    im = Image.new("RGB", (W, H), (13, 11, 9))
    p = Image.open(libro / "fuente/ilustraciones/i014.jpg").convert("L")
    p = ImageOps.autocontrast(p, cutoff=0.5)
    m = int(p.width * 0.05)                       # quita el margen de papel del grabado
    p = p.crop((m, m, p.width - m, p.height - m))
    k = W * 0.62 / p.width
    p = p.resize((int(p.width * k), int(p.height * k)), Image.LANCZOS)
    top = int(p.height * 0.05)
    p = p.crop((0, top, p.width, top + H))
    tono = Image.merge("RGB", [p.point(lambda v, a=a, b=b: int(a + (b - a) * v / 255)) for a, b in ((16, 236), (12, 223), (9, 198))])
    mask = Image.new("L", tono.size, 0); ImageDraw.Draw(mask).rectangle([0, 0, tono.width - 60, tono.height], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(40))
    im.paste(tono, (0, 0), mask)
    d = ImageDraw.Draw(im)
    f1, f2, f3 = ImageFont.truetype(FUENTE, 118), ImageFont.truetype(FUENTE_IT, 46), ImageFont.truetype(FUENTE, 34)
    x = 770
    d.text((x, 190), "EL", font=f1, fill=(238, 228, 208))
    d.text((x, 310), "CUERVO", font=f1, fill=(238, 228, 208))
    d.text((x + 4, 450), "Edgar Allan Poe", font=f2, fill=(205, 195, 175))
    d.text((x + 4, 530), "«¡Nunca más!»", font=f3, fill=(196, 52, 40))
    im.save(salida, quality=92)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--libro", required=True)
    ap.add_argument("--calidad", default="final", choices=["borrador", "final"])
    a = ap.parse_args()
    libro = Path(a.libro); slug = libro.name
    g = json.loads((libro / "guion.json").read_text(encoding="utf-8"))
    video = libro / "render" / a.calidad / "video_sin_audio.mp4"
    master = libro / "master"; master.mkdir(exist_ok=True)
    salida = master / f"{slug}_{a.calidad}.mp4"
    medida = loudnorm(video, libro / "audio/mezcla.wav", salida)
    print(f"master: {salida}  {medida['input_i']} LUFS, pico {medida['input_tp']} dBTP")
    if a.calidad != "final":
        return
    ini_est = {}
    for e in g["enunciados"]:
        if e["lineas"] and e["estrofa"] not in ini_est:
            ini_est[e["estrofa"]] = e["ini"]
    caps = [f"{mmss(0 if s is None else ini_est[s] - 1.0)} {nombre}" for s, nombre in CAPITULOS]
    pub = PUBLICAR / slug; pub.mkdir(parents=True, exist_ok=True)
    (pub / "capitulos.txt").write_text("\n".join(caps) + "\n", encoding="utf-8")
    desc = f"""El cuervo — Edgar Allan Poe
Traducción de Juan Antonio Pérez Bonalde · Láminas hechas con IA al estilo de Gustave Doré

Uno de los poemas más famosos de la literatura, en la clásica traducción venezolana de Pérez Bonalde (1887), con láminas nuevas generadas con inteligencia artificial, inspiradas en los grabados que Gustave Doré dibujó para la edición de 1884.

Capítulos
{chr(10).join(caps)}

Créditos
· Texto: «The Raven» (1845), Edgar Allan Poe. Traducción: Juan Antonio Pérez Bonalde (1887), según la edición de «Poemas» (Montevideo, Claudio García, 1919).
· Láminas: generadas con IA al estilo de Gustave Doré y animadas para este video.
· Viñetas del título y del final: Gustave Doré, para «The Raven» (Harper & Brothers, Nueva York, 1884).
· El poema, la traducción y las viñetas de Doré son obras de dominio público.
· Narración: voz sintética. Ambiente sonoro: sintetizado para este video.

#ElCuervo #EdgarAllanPoe #Poesía #GustaveDoré #LibrosAnimados
"""
    (pub / "descripcion.txt").write_text(desc, encoding="utf-8")
    shutil.copy(salida, pub / f"{slug}_youtube.mp4")
    shutil.copy(libro / "subtitulos.srt", pub / "subtitulos_es.srt")
    miniatura(libro, pub / "miniatura.jpg")
    print("publicar:", pub); print("\n".join(caps))


if __name__ == "__main__":
    main()
