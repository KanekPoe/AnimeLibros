# Correr el pipeline en el entorno en la nube de Claude Code

Además de la T440s, el pipeline corre completo en el contenedor de Claude Code en la nube (Ubuntu, Python 3.13, ffmpeg 6.1, 4 núcleos, 15 GB de RAM, sin GPU). Sirve para prototipos y, si el tiempo alcanza, también para el video de producción.

## Uso

```bash
bash herramientas/preparar_entorno.sh el_cuervo   # venv, modelos de Kokoro y fuentes (verificadas por sha256)
bash herramientas/producir.sh el_cuervo borrador  # prototipo 960x540 @ 12 fps
bash herramientas/producir.sh el_cuervo final     # producción 1920x1080 @ 24 fps
bash herramientas/instalar_blender.sh             # Blender 4.5.16 LTS en /opt/blender (opcional)
```

- `herramientas/entorno.sh` decide las rutas: si existe `/mnt/contenido/animalibros` (T440s) usa esa; si no, todo va a `<repo>/datos/`, que git ignora. Se pueden forzar con `ANIMALIBROS_DATOS`, `ANIMALIBROS_MODELOS_VOZ` y `ANIMALIBROS_PY`.
- El paquete para YouTube queda en `datos/publicar/<libro>/`.
- **El contenedor es efímero.** `datos/` no se sube a git y se pierde cuando se recicla la sesión. Hay que descargar el master antes. Volver a producir desde cero solo toma unos minutos, porque las fuentes y los modelos se bajan solos.

## Tiempos medidos (*El cuervo*, 7.4 min de video)

| Etapa | Nube, borrador | Nube, final | T440s |
|---|---|---|---|
| Preparar entorno (venv + 350 MB de modelos + fuentes) | ~1 min, una sola vez | — | — |
| Voz (Kokoro, 78 tomas) | 81 s | (caché) | ~8 min |
| Mezcla | 15 s | 15 s | — |
| Animación | 39 s | 598 s (~10 min) | — |
| Paquete (loudnorm, miniatura) | 57 s | 90 s | — |

Las tomas de voz se guardan en caché por texto, voz y velocidad: cambiar un verso solo vuelve a sintetizar ese verso.

**Total:** el borrador sale en ~3 min y el final en ~12 min (con la voz ya en caché). La sesión en la nube sí puede producir el video final; la T440s queda para lotes largos o varios libros de noche.

Resultado del final: 1920×1080, 24 fps, 7:24, −14.02 LUFS, pico −1.48 dBTP, 640 MB.

## Blender (para la animación 2.5D y vectorial)

`herramientas/instalar_blender.sh` instala **Blender 4.5.16 LTS**, la misma versión que la T440s, verificada con el sha256 oficial de blender.org. También instala las bibliotecas Mesa/EGL que necesita para renderizar sin pantalla ni GPU.

Prueba medida (2026-12-19): una lámina de Doré como textura en un plano, con la cámara moviéndose, a 1920×1080.

| Motor | Tiempo |
|---|---|
| Workbench | **0.68 s/cuadro** (~16 s por segundo de video a 24 fps) |
| Cycles, 1 muestra, CPU | ~2 s/cuadro |

Notas para armar escenas:
- Los avisos `EGL_BAD_MATCH` salen siempre sin GPU y no afectan el render.
- Con `--factory-startup` la escena trae el cubo por defecto: hay que borrarlo o empezar con `bpy.ops.wm.read_factory_settings(use_empty=True)`.
- En Workbench la textura que se ve es la del **nodo de imagen activo** (`node_tree.nodes.active`).
- Para no lavar los grabados, usar `scene.view_settings.view_transform = "Standard"` en lugar de AgX. Aun así el contraste baja un poco y hay que ajustarlo antes de producir.
