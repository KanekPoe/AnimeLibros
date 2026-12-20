# Boca sincronizada (fase 5)

`python -m boca <datos/libros/<libro>>` corre **Rhubarb Lip Sync 1.14** (DanielSWolf, modo
fonético: no depende del idioma) sobre la narración y escribe `audio/voz/boca.json` con las
formas de boca (A–H, X) y la apertura 0..1 por cuadro. El binario se baja de la página oficial
de versiones y se verifica con sha256 (`rhubarb.py`).

En una escena, una boca usa Rhubarb con el campo opcional `"metodo": "rhubarb"`; sin él, sigue
la boca por volumen de siempre. Los momentos en que habla (`enunciados` o `refranes`) no cambian.

Prueba con El cuervo (6.5–36.5 s de narración en español): Rhubarb tarda 3 s para 30 s; deja
la boca cerrada en los silencios y cambia de forma ~5.6 veces por segundo (el ritmo de las
sílabas), contra ~12.8 de la boca por volumen, que tiembla más. Correlación con el volumen 0.28:
abre en las vocales, no cuando sube la voz. Comparación en video: el narrador de i003 hablando
toda la lámina (~25 s), volumen contra Rhubarb (datos/.../comparacion/boca_i003.mp4).

Pendiente de la aprobación de Kanek para ponerlo por defecto.
