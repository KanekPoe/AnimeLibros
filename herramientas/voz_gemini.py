"""Narración con las voces de Gemini (API de Google), con un narrador y voces de personaje.

La configuración vive en libros/<libro>/voces.json. La clave no está aquí: es un secreto de red del
entorno (header x-goog-api-key para generativelanguage.googleapis.com) y el proxy la pone. Fuera de
la nube se lee de GEMINI_API_KEY.

Gemini a veces lee en voz alta la indicación de tono o cambia palabras, así que cada toma se
transcribe y se compara con el texto; si no coincide, se repite.
"""
from __future__ import annotations

import base64, difflib, hashlib, io, json, os, re, time, unicodedata, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 24000
URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
OIDO = "gemini-flash-latest"
PAUSA_PERSONAJE = 0.4      # s entre el narrador y el personaje
SONORIDAD = -20.0          # dB RMS (partes con voz) de cada toma


def _pide(modelo, cuerpo, intentos=8):
    err = ""
    for i in range(intentos):
        req = urllib.request.Request(URL.format(modelo), json.dumps(cuerpo).encode(),
                                     {"Content-Type": "application/json",
                                      "x-goog-api-key": os.environ.get("GEMINI_API_KEY", "proxy-injected")})
        try:
            d = json.load(urllib.request.urlopen(req, timeout=90))
            partes = d["candidates"][0]["content"]["parts"]
            return partes
        except urllib.error.HTTPError as e:
            err = f"{e.code} {e.read().decode(errors='replace')}"
            if e.code == 429 and "per_day" in err:
                raise SinCuota(f"{modelo}: cuota diaria agotada; las tomas hechas se conservan, vuelve a correrlo mañana")
            if e.code in (400, 401, 403, 404):
                raise RuntimeError(err[:500])
            m = re.search(r'"retryDelay": *"(\d+)', err)
            time.sleep(min(65, int(m.group(1)) + 1 if m else 5 * (i + 1)))
        except (KeyError, IndexError, OSError) as e:      # respuesta vacía o corte de red
            err = repr(e); time.sleep(3 * (i + 1))
    raise RuntimeError(f"{modelo}: {err[:700]}")


def _palabras(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.findall(r"\w+", s)


def _parecido(a, b):
    """Compara sin espacios (media noche = medianoche)."""
    return difflib.SequenceMatcher(None, "".join(_palabras(a)), "".join(_palabras(b)), autojunk=False).ratio()


def _habla(modelo, voz, texto):
    p = _pide(modelo, {"contents": [{"parts": [{"text": texto}]}], "generationConfig": {
        "responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voz}}}}})
    d = next(x["inlineData"] for x in p if "inlineData" in x)
    b = base64.b64decode(d["data"])
    if b[:4] == b"RIFF":
        a, sr = sf.read(io.BytesIO(b), dtype="float32", always_2d=True); a = a[:, 0]
    else:
        a = np.frombuffer(b, "<i2").astype(np.float32) / 32768
        sr = int((re.search(r"rate=(\d+)", d["mimeType"]) or [0, SR])[1])
    assert sr == SR, sr
    return a


def _oye(a):
    b = io.BytesIO(); sf.write(b, a, SR, format="WAV", subtype="PCM_16")
    p = _pide(OIDO, {"contents": [{"parts": [{"text": "Transcribe literalmente todo lo que se dice en español. Solo la transcripción."},
              {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(b.getvalue()).decode()}}]}]})
    return "".join(x.get("text", "") for x in p).strip()


def _recorta(a, umbral=0.006):
    i = np.where(np.abs(a) > umbral)[0]
    return a if not len(i) else a[max(0, i[0] - int(.03 * SR)): i[-1] + int(.12 * SR)]


def _nivela(a, db=0.0):
    n = SR // 20
    r = np.array([np.sqrt(np.mean(a[i:i + n] ** 2)) for i in range(0, max(1, len(a) - n), n)])
    voz = np.sqrt(np.mean(r[r > r.max() * 0.1] ** 2))
    a = a * 10 ** ((SONORIDAD + db) / 20) / voz
    return a * min(1.0, 0.95 / np.abs(a).max())


class SinCuota(RuntimeError):
    """Se acabó la cuota diaria de Google para el modelo."""


class Voces:
    def __init__(self, conf: dict, tomas: Path):
        self.c, self.tomas = conf, tomas
        self.dudas = []

    def _toma(self, quien, texto, vez=0):
        """Como _graba, pero si no hay cuota para una repetición usa una toma anterior del mismo texto."""
        try:
            return self._graba(quien, texto, vez)
        except SinCuota:
            for k in range(vez - 1, -1, -1):
                try:
                    a = self._graba(quien, texto, k)
                    print(f"  ⚠ sin cuota: «{texto}» n.º {vez + 1} reutiliza la toma {k + 1}", flush=True)
                    return a
                except SinCuota:
                    continue
            raise

    def _graba(self, quien, texto, vez):
        """Toma cruda verificada, guardada por contenido (se reutiliza si nada cambió).
        vez: número de repetición del mismo enunciado, para que un estribillo no suene calcado."""
        q = self.c["narrador"] if quien == "narrador" else self.c["personajes"][quien]
        clave = hashlib.sha1(f"{self.c['modelo']}|{q['voz']}|{q['indicacion']}|{texto}{f'|{vez}' if vez else ''}".encode()).hexdigest()[:14]
        f = self.tomas / f"g_{clave}.wav"
        if f.exists():
            return sf.read(f, dtype="float32")[0]
        mejor = (-1.0, None, "")
        for k in range(5):
            a = _recorta(_habla(self.c["modelo"], q["voz"], (q["indicacion"] if k < 3 else "") + texto))
            oido = _oye(a); p = _parecido(texto, oido)
            if p > mejor[0]:
                mejor = (p, a, oido)
            if p >= 0.93:
                break
        p, a, oido = mejor
        if p < 0.93:
            self.dudas.append((quien, texto, oido, round(p, 2)))
        if p < 0.8:
            raise RuntimeError(f"no salió una toma fiel de «{texto}»: «{oido}»")
        sf.write(f, a, SR)
        return a

    def partes(self, texto):
        for x in self.c.get("pasajes", []):
            m = re.search(x["patron"], texto)
            if m:
                return [("narrador", texto[:m.start(1)].strip()), (x["personaje"], m.group(1))]
        return [("narrador", texto)]

    def prepara(self, textos, hilos=4):
        """Genera en paralelo todas las tomas que falten."""
        self.veces, t = {}, []
        for x in textos:
            k = self.veces[x] = self.veces.get(x, -1) + 1
            t += [(*p, k) for p in self.partes(x)]
        t = list(dict.fromkeys(t)); self.veces = {}
        with ThreadPoolExecutor(hilos) as ex:
            for i, _ in enumerate(ex.map(lambda p: self._toma(*p), t), 1):
                if i % 10 == 0 or i == len(t):
                    print(f"  tomas {i}/{len(t)}", flush=True)

    def _efecto(self, quien, a):
        q = self.c["personajes"][quien]
        from pedalboard import Pedalboard, PitchShift, Reverb
        a = np.concatenate([a, np.zeros(int(1.2 * SR), np.float32)])      # cola para el eco
        e = q.get("eco", 0)
        return Pedalboard([PitchShift(q.get("tono", 0)), Reverb(room_size=0.75, damping=0.5, wet_level=e, dry_level=1.0)])(a, SR)

    def sintetizar(self, texto):
        """→ audio, y segundo en que entra el personaje (None si no hay)."""
        out, entra, t = [], None, 0
        vez = self.veces[texto] = self.veces.get(texto, -1) + 1
        for quien, tx in self.partes(texto):
            a = _nivela(self._toma(quien, tx, vez))
            if quien != "narrador":
                s = np.zeros(int(PAUSA_PERSONAJE * SR), np.float32); out.append(s); t += len(s)
                entra = t / SR
                a = self._efecto(quien, a) * 10 ** (self.c["personajes"][quien].get("ganancia_db", 0) / 20)
                a = a * min(1.0, 0.97 / np.abs(a).max())
            out.append(a); t += len(a)
        return np.concatenate(out).astype(np.float32), entra
