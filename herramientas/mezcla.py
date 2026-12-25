#!/usr/bin/env python3
"""Mezcla de audio: narración + ambiente sintetizado (sin música con derechos).

Ambiente procedural a 48 kHz estéreo: viento, drone grave, crepitar de brasas,
golpes en la puerta, aleteo y un golpe sordo en cada "¡Nunca más!". La narración
lleva una reverb ligera de habitación. Escribe audio/mezcla.wav (48 kHz, 24 bit).

Uso (T440s):  /mnt/contenido/anime_3412/venv/bin/python mezcla.py --libro .../el_cuervo
"""
import argparse, json, re
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt, resample_poly

SR = 48000
COLA = 6.0
rng = np.random.default_rng(11)


def db(x):
    return 10 ** (x / 20)


def filtro(x, tipo, f):
    return sosfilt(butter(2, f, btype=tipo, fs=SR, output="sos"), x, axis=0)


def viento(n):
    r = rng.normal(0, 1, (n, 2))
    r = filtro(filtro(r, "lowpass", 650), "highpass", 60)
    t = np.arange(n) / SR
    lfo = 0.55 + 0.45 * np.sin(2 * np.pi * 0.071 * t)[:, None] * np.sin(2 * np.pi * 0.023 * t + 1)[:, None]
    return r / np.abs(r).max() * lfo


def drone(n):
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    for f, a in [(55.0, 1.0), (82.41, 0.55), (110.0, 0.35), (164.8, 0.12)]:
        for c, det in enumerate((-0.15, 0.15)):
            out[:, c] += a * np.sin(2 * np.pi * (f + det) * t + c) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.05 * t + f))
    return filtro(out, "lowpass", 400) / 2.2


def brasas(n):
    out = np.zeros((n, 2))
    t = 0.0
    while True:
        t += rng.exponential(1 / 7.0)
        i = int(t * SR)
        if i >= n - 800:
            break
        L = rng.integers(60, 500)
        b = rng.normal(0, 1, L) * np.exp(-np.arange(L) / (L / 4)) * rng.uniform(0.2, 1.0)
        p = rng.uniform(0.2, 0.8)
        out[i:i + L, 0] += b * (1 - p); out[i:i + L, 1] += b * p
    return filtro(filtro(out, "highpass", 900), "lowpass", 6000)


def golpe_puerta():
    L = int(0.35 * SR); t = np.arange(L) / SR
    s = np.sin(2 * np.pi * 105 * t) * np.exp(-t / 0.05) + 0.5 * np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.03)
    s += filtro(rng.normal(0, 1, L) * np.exp(-t / 0.012), "bandpass", [250, 1500]) * 0.8
    return s / np.abs(s).max()


def aleteo(dur=1.8):
    L = int(dur * SR); t = np.arange(L) / SR
    env = np.clip(np.sin(np.pi * t / dur), 0, 1) * (0.5 + 0.5 * np.sin(2 * np.pi * 8.5 * t) ** 2)
    s = filtro(rng.normal(0, 1, L), "bandpass", [350, 3200]) * env
    return s / np.abs(s).max()


def boom():
    L = int(2.4 * SR); t = np.arange(L) / SR
    s = np.sin(2 * np.pi * (44 - 6 * t) * t) * np.exp(-t / 0.7)
    s += filtro(rng.normal(0, 1, L) * np.exp(-t / 0.25), "lowpass", 180) * 0.6
    return s / np.abs(s).max()


def pegar(dest, x, t, gan, pan=0.5):
    i = int(t * SR)
    if i < 0 or i >= len(dest):
        return
    x = x[: len(dest) - i]
    dest[i:i + len(x), 0] += x * gan * (1 - pan) * 2 ** 0.5
    dest[i:i + len(x), 1] += x * gan * pan * 2 ** 0.5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--libro", required=True)
    a = ap.parse_args()
    libro = Path(a.libro)
    g = json.loads((libro / "guion.json").read_text(encoding="utf-8"))
    voz, sr = sf.read(libro / "audio/voz/narracion.wav")
    voz = resample_poly(voz, SR, sr)
    try:
        from pedalboard import Pedalboard, Reverb, HighpassFilter, Compressor
        pb = Pedalboard([HighpassFilter(70), Compressor(threshold_db=-20, ratio=2.5), Reverb(room_size=0.32, damping=0.6, wet_level=0.13, dry_level=0.9, width=0.8)])
        voz2 = pb(np.stack([voz, voz]).astype(np.float32), SR).T
    except ImportError:
        voz2 = np.stack([voz, voz], 1)
    n = int((g["duracion"] + COLA) * SR)
    mezcla = np.zeros((n, 2))
    mezcla[: min(n, len(voz2))] += voz2[:n] * db(-3)

    amb = viento(n) * db(-27) + drone(n) * db(-25) + brasas(n) * db(-33)
    t = np.arange(n) / SR
    ini_poema = g["enunciados"][1]["ini"] - 1.5
    entrada = np.clip((t - 0.0) / 4.0, 0, 1); salida = np.clip((g["duracion"] + COLA - 0.3 - t) / 4.5, 0, 1)
    amb *= (entrada * salida)[:, None]

    knock = golpe_puerta(); alas = aleteo(); bum = boom()
    for e in g["enunciados"]:
        v = e["voz"]
        if re.search(r"puerta oí llamar|a tocar\W*$|llamar de nuevo", v):
            for k, dt in enumerate((0.0, 0.32, 0.62)):
                pegar(mezcla, knock, e["fin"] + 0.08 + dt, db(-14 - 2 * k), 0.38)
        if v.startswith("La ventana abrí"):
            pegar(mezcla, alas, e["ini"] + 1.0, db(-20), 0.6)
        if v.startswith("Dijo el cuervo") or re.search(r"[Nn]unca jamás!?$", v):
            pegar(mezcla, bum, e.get("personaje_ini", e["ini"] + 0.15), db(-13), 0.5)
    mezcla += amb
    pico = np.abs(mezcla).max()
    if pico > 0.97:
        mezcla *= 0.97 / pico
    out = libro / "audio/mezcla.wav"
    sf.write(out, mezcla.astype(np.float32), SR, subtype="PCM_24")
    print(f"listo: {out} {n/SR:.1f} s, pico {20*np.log10(np.abs(mezcla).max()):.1f} dBFS")


if __name__ == "__main__":
    main()
