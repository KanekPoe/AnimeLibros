# Piloto 1: *El cuervo*

| | |
|---|---|
| Obra | «The Raven» (1845), Edgar Allan Poe (m. 1849) |
| Traducción | Juan Antonio Pérez Bonalde (1887; m. 1892) |
| Láminas | 24 generadas con IA al estilo de Doré (`laminas_nuevas.json`); viñetas del título y del final (i002, i026) de Gustave Doré (Harper & Brothers, 1884; m. 1883) |
| Estado legal | Texto, traducción y viñetas de Doré: dominio público en México, EE. UU. y la UE (autor, traductor e ilustrador fallecidos hace más de 100 años) |
| Fuente del texto | *Poemas* de Poe (Montevideo: Claudio García, 1919), Project Gutenberg #25807, `25807.txt` sha256 `d0f38ff5…0e9b341` |
| Fuente de los grabados originales | Project Gutenberg #17192, `17192-h.zip` sha256 `7d63c6f7…0fcf14fb` (láminas de ~550×800 px) |

Project Gutenberg no se menciona dentro del video: su marca tiene condiciones propias. Las obras sí son libres.

## Cómo se produjo (todo en la T440s, solo CPU, sin Colab)

```
poema.txt ─► voz.py (Kokoro em_alex, 0.88×) ─► narracion.wav + guion.json + subtitulos.srt
          ─► mezcla.py (reverb + viento, drone, brasas, golpes, aleteo, "boom" en cada ¡Nunca más!) ─► mezcla.wav
          ─► animar.py (lámina con cámara lenta, parpadeo y niebla + versos sincronizados + polvo, grano, viñeta)
          ─► empaquetar.py (−14 LUFS, capítulos, descripción, miniatura)
```

- `poema.txt` (este folder) es el texto limpio. Define qué lámina va en cada verso y cómo se pronuncian palabras antiguas (`fué {fue}`).
- Los archivos pesados están en la T440s, en `/mnt/contenido/animalibros/libros/el_cuervo/`, y el paquete final en `/mnt/contenido/animalibros/publicar/el_cuervo/`.
- Comandos: ver la cabecera de cada script en `herramientas/`, o correr todo con `bash herramientas/producir.sh el_cuervo final` (también en la nube: ver [docs/entorno-nube.md](../../docs/entorno-nube.md)).

## Decisiones y hallazgos

- **Escalado con IA descartado para grabados.** Real-ESRGAN (los 3 modelos probados en la GPU Intel de la T440s) convierte el sombreado de líneas del grabado en pintura lisa. Se usa Lanczos más un enfoque suave, que conserva la textura de Doré.
- **La voz se generó antes de animar** (lección de *Duelo*): los tiempos de cada verso salen directo de las tomas y no hace falta alinear después.
- **Voces locales probadas:** Piper es_MX (`claude-high`, `ald-medium`) y Kokoro (`em_alex`, `em_santa`, `ef_dora`). Para el piloto se eligió `em_alex`. Las muestras están en `/mnt/contenido/animalibros/pruebas_voz/`.
- La narración dura 7.3 min (78 tomas) y se sintetizó en ~8 min en la T440s.
- **Parallax 2.5D** (separar capas) queda para una segunda versión: requiere segmentación, probablemente en Colab.
