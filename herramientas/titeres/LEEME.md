# Títeres en Blender

Anima las láminas como títeres de papel sin perder el aspecto de grabado: los personajes se recortan en piezas que cuelgan de huesos (cuello, cintura, mandíbula…). Blender **solo anima la lámina**; el acabado (entintado, cámara lenta, niebla, versos, polvo, grano y viñeta) lo sigue poniendo `animar.py`.

```
libros/<libro>/escenas/<lámina>.json   ← definición de la escena (en git)
   │  recortar.py   (venv: PIL + OpenCV)
   ▼
datos/.../titeres/<lámina>/            piezas PNG con alfa, base con huecos rellenados, párpados,
   │                                   brillo y halo de la lámpara, polilla, manifiesto.json
   │  escena_blender.py   (Blender 4.5, sin pantalla, Cycles CPU, emisión pura)
   ▼
titeres/<lámina>/render/f0000.png…     + meta.json (t0, fps, cuadros)
   │  animar.py   (si existe meta.json, usa estos cuadros en ese intervalo)
   ▼
video con el acabado de siempre
```

Prueba de punta a punta: `bash herramientas/titeres/prueba.sh el_cuervo i003 final`.

## La escena JSON

- `piezas`: un polígono (en px de la lámina original), un `pivote` (la articulación), un `padre` (jerarquía de huesos) y una capa `z`. Con `hueco: true` el fondo de debajo se rellena (inpainting con grano del grabado), para que no se vea doble cuando la pieza gira. Con `hueco: "boca"`, la pieza es una mandíbula: debajo se pinta el interior oscuro de la boca.
- `parpados`: el centro y los radios del ojo; el párpado se hace con piel tomada de justo encima del ojo.
- `lampara`: zonas que brillan y el halo; `polilla`: centro y radio de su vuelo.
- `movimientos`: los parámetros de cada movimiento.

## Movimientos disponibles (en `escena_blender.py`, reutilizables)

| Movimiento | Qué hace |
|---|---|
| `respirar` | Escala vertical lenta desde la cintura |
| `cabeceo` | Giro suave con ruido orgánico (no se nota el loop) |
| `sobresalto` | Reacciona a los golpes de la puerta (los mismos instantes que usa `mezcla.py`) y luego vuelve a hundirse despacio |
| `parpadeo` | Intervalos al azar, a veces dobles; cierra rápido y abre lento. Parpadeo extra tras un susto |
| `boca` | La mandíbula baja según la envolvente de la voz en los enunciados indicados |
| `llama` | El brillo de la lámpara tiembla (suma luz, no tapa) |
| `polilla` | Vuelo errático alrededor de la lámpara, con aleteo |

Todo usa una semilla fija: la misma escena da siempre el mismo resultado.

## Medido (i003, 5 s, 1112×1600 por cuadro)

- Blender (Cycles CPU, 8 muestras): **3.7 s/cuadro**, ~7.5 min por cada 5 s a 24 fps.
- El acabado de `animar.py` para ese tramo: 11 s.
- Fidelidad: la lámina renderizada difiere del grabado original en ~2 niveles de gris en promedio.

## Limitaciones y pendientes

- **Resolución de las fuentes.** Las láminas de Gutenberg miden 550×800 px: una cara ocupa ~20 px, así que la boca y los párpados se mueven de forma muy sutil. Con escaneos de 2000 px o más (Wikimedia Commons, que bloqueó las descargas automáticas desde la nube) el mismo sistema daría mucho más detalle.
- Los polígonos se trazan a mano mirando la lámina. Falta probar la segmentación automática.
- Si la escena animada cubre solo parte del tiempo de una lámina, puede notarse un pequeño salto al entrar y salir del tramo animado: conviene animar el tramo completo de la lámina.
- Optimización: probar Workbench (≈0.7 s/cuadro, falta confirmar que respeta la transparencia de las piezas) o renderizar en Blender solo el recuadro que se mueve.
