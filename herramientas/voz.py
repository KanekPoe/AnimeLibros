#!/usr/bin/env python3
"""Narración de un poema y guion con tiempos.

Motor: Gemini si existe libros/<libro>/voces.json (ver voz_gemini.py); si no, Kokoro (local, CPU).

Lee poema.txt (formato en su cabecera), sintetiza cada enunciado por separado,
los une con pausas controladas y escribe:
  audio/voz/narracion.wav   (mono, 24 kHz)
  audio/voz/tomas/NNN.wav   (una toma por enunciado, se reutiliza si el texto no cambió)
  guion.json                (enunciados con inicio/fin, estrofa, lámina, líneas)
  subtitulos.srt

Uso (T440s):
  /mnt/contenido/modelos_voz/venv/bin/python voz.py --libro /mnt/contenido/animalibros/libros/el_cuervo
"""
import argparse, hashlib, json, re
from pathlib import Path
import numpy as np
import soundfile as sf
from rutas import MODELOS_VOZ

MODELOS = MODELOS_VOZ / "kokoro"
SR = 24000

# pausas (s)
P_ENTRE = 0.45       # entre enunciados de la misma estrofa
P_ESTROFA = 1.7      # entre estrofas
P_REFRAN = 0.75      # antes de "Dijo el cuervo"
P_INICIO = 1.0       # silencio antes del título
P_TITULO = 2.2       # después del título hablado
P_FINAL = 4.0        # cola al final


def pronunciacion(s):
    """'fué y posose {fue y posóse} —¡y nada más!' -> las N palabras antes de {..} se cambian por las N de dentro."""
    while "{" in s:
        m = re.search(r"\{([^}]*)\}", s)
        rep = m.group(1).split()
        antes = s[:m.start()].rstrip().split(" ")
        s = " ".join(antes[:len(antes) - len(rep)] + rep) + s[m.end():]
    return s


def leer_poema(ruta):
    estrofas, actual, lamina = [], [], None
    for raw in Path(ruta).read_text(encoding="utf-8").splitlines():
        if raw.startswith("#"):
            continue
        s = raw.strip()
        if not s:
            if actual:
                estrofas.append(actual); actual = []
            continue
        m = re.fullmatch(r"\[(i\d{3})\]", s)
        if m:
            lamina = m.group(1); continue
        cont = s.startswith("+")
        s = s[1:] if cont else s
        visible = re.sub(r"\s*\{[^}]*\}", "", s)
        voz = pronunciacion(s)
        if cont and actual:
            actual[-1]["lineas"].append(visible)
            actual[-1]["voz"] += " " + voz
        else:
            actual.append(dict(lineas=[visible], voz=voz, lamina=lamina))
    if actual:
        estrofas.append(actual)
    return estrofas


def texto_para_voz(t):
    t = t.replace("«", "").replace("»", "")
    t = re.sub(r"\s*—\s*", ", ", t)
    t = re.sub(r"\.\.\.+", ",", t)
    t = re.sub(r"\s*,\s*(,\s*)+", ", ", t)
    t = re.sub(r"^\s*,\s*", "", t)
    t = re.sub(r"([?!¿¡])\s*,", r"\1", t)
    t = re.sub(r"[,\s]+$", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def ts(x):
    ms = int(round(x * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def recortar(a, umbral=0.004):
    idx = np.where(np.abs(a) > umbral)[0]
    if len(idx) == 0:
        return a
    i0 = max(0, idx[0] - int(0.02 * SR)); i1 = min(len(a), idx[-1] + int(0.06 * SR))
    return a[i0:i1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--libro", required=True)
    ap.add_argument("--motor", choices=["auto", "gemini", "kokoro"], default="auto")
    ap.add_argument("--voz", default="em_alex")
    ap.add_argument("--velocidad", type=float, default=0.88)
    ap.add_argument("--titulo", default="El cuervo. De Edgar Allan Poe. Traducción de Juan Antonio Pérez Bonalde.")
    a = ap.parse_args()

    libro = Path(a.libro)
    conf = Path(__file__).resolve().parent.parent / "libros" / libro.resolve().name / "voces.json"
    gemini = a.motor == "gemini" or (a.motor == "auto" and conf.exists())
    if not gemini:
        from kokoro_onnx import Kokoro
        k = Kokoro(str(MODELOS / "kokoro-v1.0.onnx"), str(MODELOS / "voices-v1.0.bin"))
    estrofas = leer_poema(libro / "fuente/texto/poema.txt")
    tomas = libro / "audio/voz/tomas"; tomas.mkdir(parents=True, exist_ok=True)

    if gemini:
        from voz_gemini import Voces
        voces = Voces(json.loads(conf.read_text(encoding="utf-8")), tomas)
        a.voz, a.velocidad = f"gemini:{voces.c['narrador']['voz']}", 1.0
        voces.prepara([texto_para_voz(a.titulo)] + [texto_para_voz(u["voz"]) for est in estrofas for u in est])
        for d in voces.dudas:
            print("  ⚠ toma por revisar:", *d)

    entra = {}      # n → segundo de la toma en que habla el personaje

    def sintetizar(texto, n):
        if gemini:
            audio, s = voces.sintetizar(texto)
            if s is not None:
                entra[n] = s
            return audio
        clave = hashlib.sha1(f"{a.voz}|{a.velocidad}|{texto}".encode()).hexdigest()[:12]
        f = tomas / f"{n:03d}_{clave}.wav"
        if f.exists():
            return sf.read(f)[0].astype(np.float32)
        audio, sr = k.create(texto, voice=a.voz, speed=a.velocidad, lang="es")
        assert sr == SR
        audio = recortar(np.asarray(audio, np.float32))
        sf.write(f, audio, SR)
        return audio

    partes, enunciados, t = [np.zeros(int(P_INICIO * SR), np.float32)], [], P_INICIO
    # título hablado
    au = sintetizar(texto_para_voz(a.titulo), 0)
    enunciados.append(dict(n=0, estrofa=-1, lamina="titulo", lineas=[], voz=a.titulo, ini=round(t, 3), fin=round(t + len(au) / SR, 3)))
    partes.append(au); t += len(au) / SR
    partes.append(np.zeros(int(P_TITULO * SR), np.float32)); t += P_TITULO

    n = 1
    for ie, est in enumerate(estrofas):
        for iu, u in enumerate(est):
            if iu > 0:
                p = P_REFRAN if u["voz"].startswith("Dijo el cuervo") else P_ENTRE
                partes.append(np.zeros(int(p * SR), np.float32)); t += p
            texto = texto_para_voz(u["voz"])
            au = sintetizar(texto, n)
            print(f"{n:03d} est{ie+1:02d} {len(au)/SR:5.2f}s  {texto[:70]}", flush=True)
            enunciados.append(dict(n=n, estrofa=ie, lamina=u["lamina"], lineas=u["lineas"], voz=texto,
                                   ini=round(t, 3), fin=round(t + len(au) / SR, 3)))
            if n in entra:
                enunciados[-1]["personaje_ini"] = round(t + entra[n], 3)
            partes.append(au); t += len(au) / SR; n += 1
        p = P_ESTROFA if ie < len(estrofas) - 1 else P_FINAL
        partes.append(np.zeros(int(p * SR), np.float32)); t += p

    total = np.concatenate(partes)
    out = libro / "audio/voz/narracion.wav"
    sf.write(out, total, SR)
    guion = dict(voz=a.voz, velocidad=a.velocidad, sr=SR, duracion=round(len(total) / SR, 3),
                 estrofas=len(estrofas), enunciados=enunciados)
    (libro / "guion.json").write_text(json.dumps(guion, ensure_ascii=False, indent=1), encoding="utf-8")
    srt = []
    for i, e in enumerate([e for e in enunciados if e["lineas"]], 1):
        srt.append(f"{i}\n{ts(e['ini'])} --> {ts(e['fin'] + 0.3)}\n" + "\n".join(e["lineas"]) + "\n")
    (libro / "subtitulos.srt").write_text("\n".join(srt), encoding="utf-8")
    print(f"listo: {len(enunciados)} enunciados, {len(total)/SR/60:.2f} min -> {out}")


if __name__ == "__main__":
    main()
