# Contexto: recursos y aprendizajes de los proyectos anteriores

Se revisó la sesión "Revisión ANIME_IA_3_SEGUNDOS" (6-18 dic 2026, carpeta `Desktop\L14`), que abarca dos proyectos: el anime *3.412 Segundos* y la serie de video *Duelo*. Este documento reúne lo que **AnimaLibros puede reutilizar sin gastar nada**.

> Por si el repo se hace público, aquí no van IPs, usuarios, llaves ni datos personales. Esos datos están en las notas locales de L14.

---

## 1. Hardware ya disponible

| Máquina | Rol | Datos medidos |
|---|---|---|
| **L14** (Windows, Ryzen 5 5650U, 12 hilos, Vega 7, ~15 GB) | Mesa de trabajo: pruebas, interactivo, ensamblado | Python→FFmpeg 68.6 ms/cuadro · ModernGL 39 fps · Blender Workbench 0.34 s/cuadro · Real-ESRGAN ×2 en 6.5 s/imagen · EbSynth CLI en 17 s |
| **T440s** (Linux, siempre encendida, 1.7 TB) | Taller nocturno: lotes largos de CPU, almacenamiento maestro, Manim | Blender Workbench 0.51 s/cuadro con GPU Intel · FFmpeg de un master de 1 min en ~11 min. Se accede por SSH (Tailscale), sin contraseña. |
| **Google Colab** (CLI conectado) | Ráfagas de GPU (NVIDIA L4, 23 GB) | ~591 UC al 13 dic; L4 ≈ 2.73 UC/h → **~200 h de GPU**. Parte está reservada para investigación de *Duelo*. Las UC pueden caducar (~90 días). |

## 2. Software ya instalado (sin costo)

- **L14:** Blender 4.5.10, Krita 5.3.5, Kdenlive 26.08, Audacity 4, FFmpeg 9.1, Real-ESRGAN ncnn-vulkan (modelos anime), EbSynth CLI, y un venv de Python con Pillow, pycairo, moderngl, pedalboard y scipy. También hay scripts base: `cold_open.py`, `shader_render.py`, `audio_fx.py`, `blender_25d_bench.py`, `lut_gen.py`.
- **T440s:** Blender 4.5.16, Manim CE 0.22.1, FFmpeg 6.1, voces **Kokoro-82M** y **Piper es_MX**, **Parakeet TDT** (transcripción, útil para alinear subtítulos), rsync.
- **Voz con Gemini TTS:** ya se usó en *Duelo* (voz "Fenrir"), con una API key local en `.env`. Nunca se lee, imprime ni sube.

## 3. Pipeline probado en *Duelo* (reutilizable casi tal cual)

```
narracion.json → voz.py (TTS) → alinear.py (frases a pausas reales) → escenas (Manim/Python)
   → componer.py (ffmpeg: overlays, concat, subtítulos) → empaquetar.py (−14 LUFS, capítulos, .srt)
```

- **Fichas con puerta de aprobación:** borrador → el usuario aprueba ("Sí, firma") → sellar (sha256 de activos y audio) → validar → render final. `render_final.sh` no arranca si falta algún sello.
- **Fase A / Fase B:** la Fase A es el boceto barato y local, y se itera ahí todo lo necesario. A Colab solo va lo aprobado y sellado, en un lote por sesión: se descarga y luego `colab stop`.
- **Regla:** lo que se puede renderizar en CPU (Manim, PIL, ffmpeg) nunca va a Colab.

## 4. Lecciones aprendidas

1. **Regenerar la voz después de animar desincroniza** (hasta 4.9 s). Siempre: voz → alinear → animar.
2. **Descargar antes de `colab stop`.** En *Duelo* se perdieron 14 modelos por no hacerlo, y una sesión quedó ociosa 1h45 porque el proceso que vigilaba el lote perdió la conexión.
3. En Windows, `python` sin ruta se cuelga (es el stub de la Store): hay que usar el venv. `colab.exe` va directo, y en Git Bash se necesita `MSYS_NO_PATHCONV=1`.
4. Los mp4 de más de 30 MiB solo se ven en la app de escritorio, no en el teléfono.
5. Respaldar antes de sobrescribir y no borrar documentos anteriores.

## 5. Preferencias del autor observadas

- Quiere **animaciones vistosas** para la retención en YouTube y aprobó el estilo 2D (pixel art) por ser "más fácil de procesar y visualmente atractivo".
- Trabaja en **mesas de consenso** con Gemini usando archivos (`MESA_REDONDA.md`, `turno.json`). Los archivos de Gemini no se editan.
- Valora las respuestas honestas y las pruebas cortas antes de producir (p. ej. "haz una prueba de 5 segundos").
- En *3.412 Segundos* la regla era voz humana para el final, y Kokoro/Piper solo para el animatic.

## 6. Qué significa para AnimaLibros

| Necesidad del motion comic | Recurso existente |
|---|---|
| Ilustraciones de dominio público en alta resolución para hacer zoom | Real-ESRGAN en L14 (6.5 s por imagen ×2) |
| Separar capas para parallax 2.5D | Colab: modelos abiertos de profundidad y segmentación (por medir) · Krita para retoque manual |
| Animación de cámara y capas | Blender Workbench 2.5D (ya medido) o Python→FFmpeg |
| Niebla, velas, partículas | Shaders ModernGL (39 fps en L14) |
| Ilustraciones faltantes | Colab con modelos abiertos de imagen (por medir) |
| Narración | Gemini TTS (ya integrado) · Kokoro/Piper (gratis, local) · voz propia |
| Sincronía y subtítulos | `alinear.py` + Parakeet |
| Mezcla y entrega | `empaquetar.py` (−14 LUFS, capítulos, srt) |
| Renders largos | T440s de noche |

**Conclusión:** el camino de costo cero (análisis §9.3) **ya tiene casi toda la infraestructura construida y medida**. AnimaLibros es sobre todo trabajo de adaptación más la reutilización del pipeline de *Duelo*.

## 7. Puntos a decidir con el autor

- ¿Cuántas UC de Colab se asignan a AnimaLibros sin afectar la investigación de *Duelo*?
- ¿Voz del narrador: Gemini TTS, Kokoro/Piper o humana?
- ¿Canal de YouTube propio o compartido con *Duelo*?
- Capacidad: *Duelo* (video 01 listo para subir; faltan miniatura, título y descripción), *3.412 Segundos* (animatic del piloto *Ocre*) y AnimaLibros comparten las mismas máquinas.
