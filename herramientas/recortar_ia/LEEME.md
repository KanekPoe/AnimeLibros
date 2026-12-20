# Recorte con IA (fase 4)

Afina el recorte de las piezas de una escena y rellena el hueco que dejan, sin cambiar el
formato de la escena. `recortar.py` sigue siendo el recorte de siempre y el respaldo.

```
cd herramientas && python -m recortar_ia ../libros/el_cuervo/escenas/i017.json
   → datos/.../titeres_ia/<lámina>/   pieza_*.png, mascaras/, fondo_limpio.png (= base.png),
                                     manifiesto.json, recorte_ia.json (qué método usó cada pieza)
```

Por cada pieza:

1. **SAM 3** con el texto del campo opcional `prompt_recorte` (p. ej. `"raven"`). Su descarga
   en huggingface.co/facebook/sam3 tiene acceso restringido (hay que aceptar la licencia con
   una cuenta y usar un token), así que **todavía no se usa**: si algún día está en
   `datos/modelos_ia/sam3/`, el informe lo dice.
2. **BiRefNet** (el ONNX «general lite» de danielgatis/rembg, con el mismo preprocesado que
   rembg, sin instalar el paquete) sobre un recorte alrededor de la pieza, limitado a una
   franja cerca del polígono: la IA afina el borde, no se lleva otra figura.
3. Si la máscara de IA no se parece a la pieza (área entre 0.55 y 1.6 veces y solape ≥ 0.5),
   se queda el **polígono** de recortar.py. Las mandíbulas siempre usan el polígono.

El fondo se rellena con **LaMa** (ONNX de opencv/inpainting_lama) solo en el hueco de las
piezas con `hueco: true`, con una máscara apenas más grande que la pieza, en una ventana
alrededor de cada hueco.

- **Caché** por huella (imagen + definición de la pieza + versión): recortar otra vez la misma
  lámina no vuelve a correr los modelos (i013: 30 s la primera vez, 1 s la segunda).
- **Modelos** en `datos/modelos_ia/`, bajados de las cuentas oficiales y verificados con sha256
  (`modelos.py`); se descargan solos la primera vez.
- **Memoria**: pico de ~6 GB por lámina (BiRefNet a 1024 px). No correrlo al mismo tiempo que
  otra cosa pesada en la máquina de 16 GB.

## Banco (i013, i017, i011)

`revision/el_cuervo/recorte_ia_banco.png`: contornos de siempre contra los de IA, y el relleno
TELEA contra LaMa.

- i013 e i017: BiRefNet sigue la silueta real del hombre (brazo, capa); el polígono era tosco.
  LaMa deja menos mancha que TELEA detrás de la cabeza.
- i011 (sombra del cuervo y hiedra) y el cuervo de i013: la IA no los ve como figura y se
  quedan con el polígono, como está previsto.

Pendiente de la aprobación de Kanek para usarlo en producción.
