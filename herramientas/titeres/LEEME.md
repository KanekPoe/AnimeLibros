# Títeres en Blender

Anima las láminas como títeres de papel sin perder el aspecto de grabado. Los personajes se recortan en piezas que cuelgan de huesos en sus articulaciones (cuello, cintura, mandíbula, hombro…). Blender **solo anima la lámina**; el acabado (entintado sepia, cámara lenta, niebla, versos, polvo, grano y viñeta) lo sigue poniendo `animar.py`.

```
libros/<libro>/escenas/<lámina>.json   ← definición de la escena (en git)
   │  recortar.py   (venv: PIL + OpenCV)
   ▼
datos/.../titeres/<lámina>/            base.png (huecos rellenados), piezas PNG con alfa, párpados,
   │                                   luces, voladores, manifiesto.json (tramos, eventos, voz)
   │  escena_blender.py   (Blender 4.5, sin pantalla, Cycles CPU, emisión pura)
   ▼
titeres/<lámina>/render/fNNNNN.png     solo el recuadro que se mueve, numerado con el cuadro del video
   │  animar.py   (pega el recuadro sobre base.png con borde suave, en los tramos de esa lámina)
   ▼
video con el acabado de siempre
```

- Todo el capítulo: `bash herramientas/producir.sh el_cuervo final` (si Blender está instalado, renderiza los títeres que falten; `TITERES=0` para no usarlos).
- Solo los títeres: `bash herramientas/titeres/todas.sh el_cuervo [i003 i014 …]`. Salta las láminas que ya están renderizadas y son más nuevas que su JSON.
- Prueba corta de 5 s: `bash herramientas/titeres/prueba.sh el_cuervo i003 final` (usa el campo `tramos` del JSON si existe).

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
| `respirar` | Escala vertical lenta desde el pivote |
| `cabeceo` | Giro suave con ruido orgánico (no se nota el loop) |
| `balanceo` | Vaivén (cortinas, hiedra, brazo que tiembla) |
| `deriva` | Desplazamiento lento (fantasmas, ángeles, nubes) |
| `reaccion` | Respuesta a eventos (`golpes` en la puerta, los mismos instantes que usa `mezcla.py`); sube rápido y vuelve despacio |
| `mirar` | Gira la cabeza durante cada «¡Nunca más!» (el cuervo) |

Todo usa una semilla fija: la misma escena da siempre el mismo resultado.

## Medido (El cuervo completo, 24 láminas)

- **11 235 cuadros en ~2 h** de Blender (0.64 s/cuadro en promedio, entre 0.10 y 1.13 según el tamaño del recuadro).
- Renderizar solo el recuadro que se mueve es **~8 veces más rápido** que la lámina entera (i003: 0.44 frente a 3.7 s/cuadro).
- Fidelidad: la lámina renderizada difiere del grabado original en ~2 niveles de gris de 255.

## Limitaciones y pendientes

- **Resolución de las fuentes.** Las láminas de Gutenberg miden 550×800 px: una cara ocupa ~20 px, así que la boca y los párpados se mueven de forma muy sutil. Con escaneos de 2000 px o más, o imágenes de apoyo generadas, el mismo sistema daría mucho más detalle.
- Los polígonos están trazados a mano mirando la lámina con cuadrícula; algunos son aproximados. Falta probar la segmentación automática.
- En piezas con hueco que se desplazan varios píxeles, el relleno puede asomar como una franja lisa en el borde (se nota en los cuervos en vuelo sobre fondo claro).
- Optimización pendiente: probar Workbench (~0.7 s/cuadro a 1080p sin recuadro; falta confirmar que respeta la transparencia) y dividir el recuadro cuando las zonas que se mueven están lejos entre sí.
