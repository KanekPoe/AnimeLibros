# Títeres

Anima las láminas como títeres de papel sin perder el aspecto de grabado. Los personajes se recortan en piezas que cuelgan de huesos en sus articulaciones (cuello, cintura, mandíbula, hombro…). El motor de títeres (el **compositor 2D**, con Blender de respaldo) **solo anima la lámina**; el acabado (entintado sepia, cámara lenta, niebla, versos, polvo, grano y viñeta) lo sigue poniendo `animar.py`.

```
libros/<libro>/escenas/<lámina>.json   ← definición de la escena (en git), validada con un esquema
   │  recortar.py   (venv: PIL + OpenCV)
   ▼
datos/.../titeres/<lámina>/            base.png (huecos rellenados), piezas PNG con alfa, párpados,
   │                                   luces, voladores, manifiesto.json (tramos, eventos, voz)
   │  python -m titeres  (compositor 2D: NumPy + OpenCV)    ·   respaldo: --motor blender
   ▼
titeres/<lámina>/render/fNNNNN.png     solo el recuadro que se mueve, numerado con el cuadro del video
   │  animar.py   (pega el recuadro sobre base.png con borde suave, en los tramos de esa lámina)
   ▼
video con el acabado de siempre
```

- Todo el capítulo: `bash herramientas/producir.sh el_cuervo final` (renderiza los títeres que falten; `--motor blender` para usar Blender; `TITERES=0` para no usarlos; `TITERES_FORZAR=1` para rehacerlos).
- Solo los títeres de un libro, en paralelo (una lámina por proceso), con revisión: `cd herramientas && python -m titeres todas el_cuervo [i003 i014 …]`. Salta las láminas al día, guarda muestras, `revision/<libro>/hoja_contacto.png` y `revision/<libro>/reporte.json` (estado `ok`, `vacio` o `error` por lámina; una lámina que falla no frena las demás).
- Un clip para revisar una escena: `cd herramientas && python -m titeres render ../libros/el_cuervo/escenas/i003.json -o i003.mp4` (`--region recuadro`, `--sin-audio`, `--motor blender`).
- Pruebas: `.venv/bin/python -m pytest herramientas/titeres/pruebas`.

### Módulos

| Archivo | Qué hace |
|---|---|
| `escena.py` | Carga la escena y la valida con un esquema (JSON Schema + padres, piezas y ciclos) |
| `capas.py` | Fondo fijo y piezas RGBA con pivote y capa; luz lineal, alfa premultiplicado, máscara erosionada 1 px |
| `efectos.py` | Una función pura por efecto: respirar (malla suave), girar (cabeceo, balanceo, aleteo), deriva, reacción, mirar, parpadeo, boca, temblor de luz, voladores. Mismas fórmulas y semillas que `escena_blender.py` |
| `render.py` | Compone el recuadro de cada cuadro (el fondo se pinta una vez) → PNG para animar.py o mp4 por tubería a ffmpeg |
| `revision.py` | Capítulo en paralelo, muestras, hoja de contacto, láminas vacías, reporte |
| `motor.py`, `__main__.py` | Línea de comandos y respaldo con Blender (`escena_blender.py`) |

## La escena JSON

Las coordenadas van en píxeles de la lámina original (p. ej. 556×800). Los tiempos se calculan solos a partir de `guion.json`: todas las veces que la lámina está en pantalla, más el fundido de entrada y salida.

| Campo | Qué es |
|---|---|
| `piezas.<n>` | `poligono` (o `caja` + `umbral` para una silueta oscura sobre fondo claro, como un cuervo en vuelo), `pivote` (la articulación), `padre` (jerarquía de huesos), `z` (capa), `hueco` y `mov` (lista de movimientos) |
| `hueco` | `true`: el fondo de debajo se rellena (inpainting con grano del grabado) para que no se vea doble al moverse; conviene en piezas pequeñas y nítidas. `false`: para piezas grandes y difusas que apenas se mueven. `"boca"`: la pieza es una mandíbula; debajo se pinta el interior oscuro de la boca |
| `parpados.<n>` | `centro` y `radios` del ojo, la `pieza` a la que va pegado y el `intervalo` entre parpadeos |
| `bocas.<n>` | `pieza` (mandíbula), `abre_px`, y `enunciados` (los números en `guion.json`) en los que habla, o `refranes: true` |
| `luces` | `tipo` (`llama`, `brasas`, `luna`, `brillo`), `zonas` (rectángulos), `halo` opcional `[x, y, radio]`, `fuerza` y `claro` (solo brilla donde el grabado ya es claro) |
| `voladores` | `polilla`, `ave` o `murcielago`; `modo: "rondar"` (alrededor de un `centro`) o `modo: "cruzar"` (cruza una `zona` cada `cada: [min, max]` segundos) |

## Movimientos (`mov`), reutilizables en cualquier pieza

| Tipo | Qué hace |
|---|---|
| `respirar` | Sube y ensancha el pecho con una malla suave desde el pivote (`"malla": false` = escala vertical simple, como en Blender) |
| `cabeceo` | Giro suave con ruido orgánico (no se nota el loop) |
| `balanceo` | Vaivén (cortinas, hiedra, brazo que tiembla) |
| `deriva` | Desplazamiento lento (fantasmas, ángeles, nubes) |
| `reaccion` | Respuesta a eventos (`golpes` en la puerta, los mismos instantes que usa `mezcla.py`); sube rápido y vuelve despacio |
| `mirar` | Gira la cabeza durante cada «¡Nunca más!» (el cuervo) |

Todo usa una semilla fija: la misma escena da siempre el mismo resultado.

## Medido (El cuervo completo, 24 láminas, nube de 4 núcleos)

| | Blender (Cycles CPU) | Compositor 2D |
|---|---|---|
| Banco i013 / i017 / i011 (ms por cuadro) | 296 / 685 / 571 | 14 / 34 / 30 |
| Mediana del banco | 571 ms | 30 ms (**19×**) |
| Etapa de títeres del capítulo (11 235 cuadros) | ~2 h | ~85 s con 4 procesos |

Ver `bench/linea_base_blender.json` y `bench/titeres_vs_blender.json`. Las dos salidas difieren en 2–3 niveles de gris de 255 (el ruido de muestreo de Cycles); dos renders con la misma escena dan archivos idénticos.

## Limitaciones y pendientes

- **Resolución de las fuentes.** Las láminas de Gutenberg miden 550×800 px: una cara ocupa ~20 px, así que la boca y los párpados se mueven de forma muy sutil. Con escaneos de 2000 px o más, o imágenes de apoyo generadas, el mismo sistema daría mucho más detalle.
- Los polígonos están trazados a mano mirando la lámina con cuadrícula; algunos son aproximados. Falta probar la segmentación automática.
- En piezas con hueco que se desplazan varios píxeles, el relleno puede asomar como una franja lisa en el borde (se nota en los cuervos en vuelo sobre fondo claro).
- La mitad del tiempo del compositor es escribir los PNG; si hiciera falta más velocidad, animar.py podría pedir cada cuadro al compositor en memoria.
