# profundidad: paneo con paralaje (Fase 5)

Depth Anything V2 **Small** (`depth-anything/Depth-Anything-V2-Small-hf`, Apache-2.0; Base y
Large tienen licencia no comercial y no se usan) estima la profundidad de la lámina; se parte
en 2 o 3 planos y animar.py mueve cada uno a su ritmo durante el paneo.

Solo en las escenas que lo piden, con un campo opcional en su JSON:

```json
"profundidad": {"planos": 3, "fuerza": 0.6}
```

- `planos`: 2 o 3. Si cambia, hay que volver a preparar los planos.
- `fuerza`: 0 a 1 (0.5 por omisión). Se lee al animar: cambiarla no pide recalcular nada.

```bash
source herramientas/entorno.sh
python -m profundidad el_cuervo            # prepara las escenas que lo piden y no están al día
python -m profundidad el_cuervo --laminas i013 --forzar
```

Salida (fuera de git) en `datos/libros/<libro>/profundidad/<lámina>/`: `profundidad.png`,
`plano_k.png` (pertenencia suave), `relleno.png` (la lámina sin lo cercano, rellenada con LaMa
de recortar_ia, o TELEA si no está) y `planos.json`.

Cómo se arma:
- La profundidad se calcula solo sobre el grabado; el margen blanco del papel cuenta como fondo.
- Los cortes son Otsu de 2 o 3 clases sobre el histograma de profundidad.
- Cada títere (pieza raíz con sus hijas) cae entero en el plano de su mediana, para que no se rompa.
- La transición entre planos es ancha (1.2 % del alto), para que un piso en rampa no se corte.
- En animar.py el fondo usa `relleno` donde había algo cercano. Cada plano tiene su propio
  recorte: los cercanos recorren 1 + 0.6·fuerza veces el paneo y se acercan un poco más; los lejanos, al revés.
  A mitad del paneo los planos coinciden con el encuadre sin paralaje.

## El modelo

La cuenta oficial publica los pesos en safetensors, no en ONNX. El ONNX se exporta una sola vez
con `exportar.py`, que verifica la huella de los pesos de la revisión fija. torch solo hace falta
para exportar y va en un entorno aparte (las instrucciones están en `exportar.py`). El ONNX
queda en `datos/modelos_ia/depth_anything_v2_small/`. La entrada es fija, 518×518: la lámina se
rellena a cuadrado con bordes reflejados, así no se deforma. Tarda 0.6 s por lámina en CPU.
