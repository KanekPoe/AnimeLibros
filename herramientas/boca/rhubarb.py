"""Rhubarb Lip Sync (DanielSWolf, modo fonético, sirve para cualquier idioma) → boca.json.

boca.json (en <libro>/audio/voz/): las formas de boca de Rhubarb con sus tiempos, y la
apertura 0..1 por cuadro del video, que recortar.py usa en las bocas con "metodo": "rhubarb".
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rutas import DATOS  # noqa: E402

VERSION = "1.14.0"
URL = f"https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v{VERSION}/Rhubarb-Lip-Sync-{VERSION}-Linux.zip"
SHA256 = "a9a9074862cff47b2d59b8bf399a678a3b0b74f9452ad6ad94cb292913dd8667"
DIR = DATOS / "herramientas_ext" / f"Rhubarb-Lip-Sync-{VERSION}-Linux"
# apertura de cada forma de Rhubarb (A: labios juntos M/B/P … D: muy abierta; X: reposo)
APERTURA = {"X": 0.0, "A": 0.0, "B": 0.3, "C": 0.6, "D": 1.0, "E": 0.55, "F": 0.25, "G": 0.2, "H": 0.45}


def binario() -> Path:
    b = DIR / "rhubarb"
    if not b.exists():
        import hashlib
        import zipfile
        DIR.parent.mkdir(parents=True, exist_ok=True)
        z = DIR.parent / "rhubarb.zip"
        subprocess.run(["curl", "-fsSL", "-o", str(z), URL], check=True)
        if hashlib.sha256(z.read_bytes()).hexdigest() != SHA256:
            z.unlink(); raise RuntimeError("la huella de Rhubarb no coincide; no se usa")
        zipfile.ZipFile(z).extractall(DIR.parent); z.unlink()
        b.chmod(0o755)
    return b


def formas(wav: Path, ini: float = 0.0, dur: float | None = None) -> list:
    """Corre Rhubarb sobre (un trozo de) la voz. Devuelve [[inicio s, fin s, forma], ...] en tiempo del video."""
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / "voz.wav"
        cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(ini)] + (["-t", str(dur)] if dur else []) + \
              ["-i", str(wav), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(w)]
        subprocess.run(cmd, check=True)
        out = Path(d) / "boca.json"
        subprocess.run([str(binario()), "-r", "phonetic", "-f", "json", "-q", str(w), "-o", str(out)], check=True)
        cues = json.loads(out.read_text())["mouthCues"]
    return [[round(c["start"] + ini, 3), round(c["end"] + ini, 3), c["value"]] for c in cues]


def apertura(fs: list, fps: int, suavizado: float = 0.35) -> dict:
    """Apertura 0..1 por cuadro, con un poco de suavizado para que no tiemble entre formas."""
    if not fs:
        return {}
    n = int(fs[-1][1] * fps) + 2
    v = np.zeros(n, np.float32)
    for a, b, f in fs:
        v[int(round(a * fps)):int(round(b * fps)) + 1] = APERTURA.get(f, 0.0)
    out = v.copy()
    for i in range(1, n):                     # sube rápido, baja un poco más lento
        out[i] = v[i] if v[i] > out[i - 1] else out[i - 1] + (v[i] - out[i - 1]) * (1 - suavizado)
    return {str(i): round(float(x), 3) for i, x in enumerate(out) if x > 0.005}


def generar(libro: Path, fps: int = 24) -> Path:
    wav = Path(libro) / "audio" / "voz" / "narracion.wav"
    fs = formas(wav)
    d = dict(fuente="rhubarb " + VERSION + " (fonético)", fps=fps, formas=fs, apertura=apertura(fs, fps))
    p = wav.parent / "boca.json"
    p.write_text(json.dumps(d, ensure_ascii=False))
    return p
