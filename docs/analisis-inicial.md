# AnimaLibros: análisis inicial

**Idea:** convertir libros de dominio público en animaciones (narración y video) con un proceso apoyado en IA que se pueda repetir.

---

## 1. Por qué tiene sentido

- **Material gratis y probado.** Historias que ya han funcionado durante siglos, sin pagar derechos.
- **Demanda constante.** Los clásicos tienen búsquedas permanentes: estudiantes, padres, gente que prefiere ver o escuchar a leer.
- **Producción en serie.** Un mismo proceso (texto → guion → arte → voz → montaje) sirve para cientos de títulos.
- **Valor añadido real.** Adaptar, ilustrar y narrar es trabajo creativo propio. Es lo que diferencia el proyecto de simplemente subir el texto.

## 2. Lo legal (lo más importante)

| Punto | Detalle |
|---|---|
| **El plazo depende del país** | EE. UU.: obras publicadas antes de 1931 (el 1 de enero de 2027 entran las de 1931). España/UE: vida del autor + 70 años. **México: vida + 100 años**, de los plazos más largos del mundo. |
| **Regla práctica** | Elegir autores muertos hace más de 100 años (antes de ~1926). Así la obra es libre en México, en EE. UU. y en Europa al mismo tiempo. |
| **Las traducciones tienen sus propios derechos** | La obra de Andersen es libre, pero una traducción al español de 1990 no lo es. **Hay que usar originales en español o hacer una traducción propia** (Claude puede traducir directamente del original). |
| **Ojo con las versiones de Disney y similares** | *Peter Pan*, *Pinocho*, *Alicia*: el libro es libre, pero los diseños de las películas no. Los personajes deben salir del texto, no parecerse a esas versiones. |
| **Plataformas** | YouTube exige declarar el contenido sintético realista y no monetiza el contenido "inauthentic" (producido en masa, repetitivo). Hace falta adaptación y estilo propios, no texto leído sobre imágenes genéricas. |

## 3. Formatos posibles

| Formato | Duración | Costo | Comentario |
|---|---|---|---|
| **Fábulas / shorts** (Esopo, Samaniego, Iriarte) | 30-90 s | Bajo | Ideal para probar el proceso y captar audiencia en Shorts/TikTok/Reels. |
| **Cuento animado** (Bécquer, Wilde, Andersen, Grimm, Poe) | 5-20 min | Medio | Lo más rentable en YouTube. Un cuento = un episodio. |
| **Motion comic / audiolibro ilustrado** | 20-60 min | Bajo-medio | Imágenes fijas con movimiento (parallax, zoom, partículas) y narración. Mucho más barato que el video generado. |
| **Novela en serie** (*Frankenstein*, *Drácula*, *La isla del tesoro*) | Episodios de 10-15 min | Alto | Gran potencial, pero exige mucha consistencia de personajes. Mejor después del piloto. |

**Estrategia de costos recomendada:** la base en *motion comic* (imágenes con animación de cámara) y video generado por IA **solo en los momentos clave**. El video generado se cobra por segundo y es lo más caro.

## 4. Proceso de producción propuesto

```
1. Texto fuente      → descarga del original (Gutenberg, Cervantes Virtual, Wikisource) y verificación de dominio público
2. Adaptación        → guion narrado por escenas (Claude), duración objetivo, tono
3. Biblia visual     → estilo, paleta, fichas de personajes y lugares (para mantener la consistencia)
4. Storyboard        → lista de planos con su prompt y su duración
5. Arte              → imágenes por plano (Higgsfield, con personajes de referencia)
6. Animación         → parallax/zoom (barato) y clips de video IA en momentos clave
7. Voz y sonido      → narrador (voz propia o clonada), música y efectos
8. Montaje           → ensamblado y subtítulos (ffmpeg / editor), miniatura y descripción
9. Publicación       → YouTube y cortes para Shorts
```

El reto técnico más grande es **la consistencia de los personajes** entre planos. Por eso el paso 3 (fichas de referencia) no se puede saltar.

## 5. Herramientas disponibles

- **Claude:** adaptación, guion, desglose en planos, prompts, traducción, scripts de automatización y montaje.
- **Higgsfield (ya conectado):** generación de imagen, video y audio, creación de voces, preset *Anime Studio* (reparto, locaciones), sala de edición.
- **ffmpeg / Python:** ensamblado automático, efecto Ken Burns/parallax, subtítulos.
- **Este repo:** guiones, biblias visuales, prompts y scripts. Los archivos pesados (imágenes, video y audio) **no** van en git: usar `.gitignore` y guardarlos en Drive o en Git LFS.

## 6. Primeros títulos sugeridos (seguros en México, EE. UU. y Europa)

**En español, sin problemas de traducción:**
- Gustavo Adolfo Bécquer (m. 1870): *Leyendas*, como *El monte de las ánimas* o *Los ojos verdes*. Góticas, cortas y muy visuales.
- Ricardo Palma (m. 1919): *Tradiciones peruanas*.
- Amado Nervo (m. 1919): cuentos.
- Félix María Samaniego / Tomás de Iriarte: fábulas en verso. Perfectas para shorts.

**Con traducción propia:**
- Oscar Wilde (m. 1900): *El príncipe feliz*, *El gigante egoísta*.
- Hans Christian Andersen (m. 1875) y los hermanos Grimm.
- Edgar Allan Poe (m. 1849): *El corazón delator*, *El gato negro*.
- Esopo: fábulas.

## 7. Riesgos

| Riesgo | Mitigación |
|---|---|
| Que no se mantengan los personajes entre planos | Fichas de referencia y pocos personajes en el piloto |
| Costo del video generado | Motion comic como base y video IA solo en momentos clave |
| Desmonetización por "contenido IA genérico" | Estilo visual propio, adaptación real, narración con personalidad |
| Error de dominio público | Lista de verificación por título (autor, año de muerte, fuente del texto, traductor) |
| Saturación del nicho en inglés | Empezar en español, donde hay menos competencia de calidad |

## 8. Recomendación: piloto

1. **Un cuento corto en español** (p. ej. *El monte de las ánimas*, de Bécquer) en formato motion comic de 5-8 min, con 2-3 clips de video IA.
2. **3 fábulas en shorts** con el mismo proceso, para medir costo y tiempo por minuto.
3. Documentar el costo y el tiempo reales, y luego decidir si escalar a series o novelas.

## 9. Presupuesto en Higgsfield (consultado el 2026-12-18)

**Costos reales en créditos** (cotizados con los modelos por defecto):

| Generación | Modelo por defecto | Créditos |
|---|---|---|
| 1 imagen 16:9 | nano_banana_3 | **0.75** |
| Clip de video de 5 s | seedance_2_5 | **35** (= 7 créditos/segundo) |
| Clip de video de 10 s | seedance_2_5 | **70** |

Saldo actual: 0 créditos, plan gratuito.

**Planes** (precios de la página de Higgsfield con facturación anual; el pago mensual sale más caro):

| Plan | Créditos/mes | USD/mes (anual) | USD por crédito |
|---|---|---|---|
| Starter | 200 | $15 | $0.075 |
| Plus | 1,000 | $25 | $0.025 |
| Ultra | 3,000 | $45 | $0.015 |

**Estimación del piloto** (incluye repeticiones y descartes):

| Pieza | Cálculo | Créditos |
|---|---|---|
| Fichas de personajes y lugares | ~20 imágenes × 0.75 | 15 |
| Cuento de ~6 min (motion comic) | ~60 planos × 3 intentos × 0.75 | 135 |
| Clips de video en momentos clave | 3 clips de 5 s × 2 intentos × 35 | 210 |
| 3 fábulas en short (~60 s c/u) | 3 × (30 imágenes × 0.75 + 2 clips de 5 s × 35) | ~280 |
| **Total aproximado** | | **~640** |

**Conclusión:**
- **Starter (200) no alcanza** ni para el cuento solo.
- **Plus (1,000) cubre el piloto completo** y deja margen para pruebas.
- Las imágenes son casi gratis. **El video es lo caro** (~47 imágenes = 1 clip de 5 s). Esto confirma la estrategia de usar motion comic como base.
- La narración no está incluida: se puede grabar con voz propia (gratis) o cotizar la voz IA aparte.
- Recomendación: pagar **un mes de Plus en modalidad mensual** para el piloto y decidir el plan anual con los costos reales ya medidos.

**Modelos de video más baratos en Higgsfield** (clip de 5 s, 16:9, cotizado el 2026-12-18):

| Modelo | Resolución | Créditos | ~MXN con Plus | Uso sugerido |
|---|---|---|---|---|
| Grok Video 1.5 Lite (xAI) | 720p | **5** | ~$2.50 | Animar una imagen ya aprobada (primer cuadro). Movimiento simple. |
| MAGI-2 (Sand AI) | 1080p | **12.5** | ~$6.30 | Bajo costo, con audio, render lento |
| Seedance 2.5, borrador | 480p | **15** | ~$7.50 | Iterar barato; luego se finaliza solo el bueno |
| Seedance 2.5 | 720p | 35 | ~$17.60 | Momentos clave de máxima calidad |

Con Grok Lite y MAGI-2, **el video en Higgsfield queda al nivel de precio de Dreamina**, y yo puedo generarlo directo. Falta probar la calidad de cada modelo con el estilo del proyecto.

**Piloto revisado en Higgsfield:** ~290 imágenes × 0.75 (≈220) + 12 clips × 2 intentos con MAGI-2/Grok (≈120-300) ≈ **350-520 créditos**. Plus (1,000) alcanza con margen.

**Precios reales de los planes de Higgsfield** (página oficial, 2026-12-18; sin IVA; TC ~20.12):

| Plan | Mensual | Renovación mensual | Anual (por mes) | Créditos/mes |
|---|---|---|---|---|
| Starter | $15 USD (~$302 MXN) | $15 | — | 200 (solo modelos "seleccionados") |
| Plus | **$39 USD el 1er mes (~$785 MXN)** | **$49 (~$986 MXN)** | $25 ($300 en un pago) | 1,000 (todos los modelos) |
| Ultra | $79 el 1er mes | $129 | — | 3,000 |

Precios por generación según la página: Nano Banana 3 = 0.5 créditos (1K) / 0.75 (2K); Happy Wan 720p = 10 / 5 s; Seedance 2.5 = 35 (720p) / 80 (1080p) por 5 s.

⚠️ **Lo ilimitado y las generaciones gratis NO funcionan por MCP.** La página dice que solo se usan desde la web de higgsfield.ai, no desde MCP/CLI, Canvas ni Supercomputer. **Cuando yo genero, solo se gastan créditos.** Los días ilimitados de Seedance 2.6 (14 días en Plus, y al parecer solo con plan anual) son trabajo manual en la web, igual que en Dreamina.

**Costo por unidad, corregido (Plus mensual, $39 → $49):**

| | MXN (1er mes) | MXN (renovación) |
|---|---|---|
| Imagen Nano Banana 3 2K (0.75) | ~$0.59 | ~$0.74 |
| Clip de 5 s, Grok Lite (5) | ~$3.90 | ~$4.90 |
| Clip de 5 s, MAGI-2 1080p (12.5) | ~$9.80 | ~$12.30 |
| Clip de 5 s, Seedance 2.5 720p (35) | ~$27.50 | ~$34.50 |

### 9.1 Comparación con Dreamina (CapCut), 2026-12-18

Precios de la captura: promoción de Black Friday, facturación mensual, en MXN.

| Plan | Precio promo (normal) | Créditos/mes | Imágenes GPT Image 2.5 | Videos | Seedance 2.6 ilimitado (720p, clips ≤30 s) |
|---|---|---|---|---|---|
| Básico | $83 ($265) | 1,575 | 262 | 45 (Seedance 2.0 Fast) | 1 día |
| Estándar | $217 ($619) | 3,885 | 647 | 111 (Seedance 2.0 Fast) | 1 día |
| Avanzado | $383 ($675 con otros métodos) | 8,645 | 1,440 | 172 (Seedance 2.5) | 7 días |
| Ultra | $2,050 ($8,913) | 59,000 | 9,833 | 1,311 (Seedance 2.5) | 7 días |

Equivalencias: ~6 créditos por imagen y ~35-50 por video.

**Costo por unidad (MXN):**

| | Imagen | Clip de video (~5 s) |
|---|---|---|
| Higgsfield Plus (~$503/mes en plan anual) | ~$0.38 | ~$17.60 (Seedance 2.5) / ~$2.50 (Grok Lite) |
| Higgsfield Plus (mensual, $785 → $986) | ~$0.59-0.74 | ~$27-35 (Seedance 2.5) / ~$4-5 (Grok Lite) |
| Dreamina Estándar (promo) | ~$0.33 | ~$1.95 (Seedance 2.0 Fast) |
| Dreamina Avanzado (promo) | ~$0.27 | ~$2.23 (Seedance 2.5) |

**Modelos ilimitados por plan** (segunda captura; "1 mil" y "2 mil" probablemente significan resolución 1K/2K):

| Plan | Video ilimitado (Seedance 2.6 / 2.6 Flash, 720p) | Imagen ilimitada (Nano Banana 3, GPT Image 2.6) | Descuento Seedance 2.6 720p |
|---|---|---|---|
| Básico | ✗ en la lista (el banner dice 1 día: contradicción) | 1K, 7 días | — |
| Estándar | 1 día | 1K, 14 días | 19 % |
| Avanzado | 7 días | **2K, 30 días** | 19 % |
| Ultra | 7 días | 2K, 30 días | 19 % |

**Implicación:** con **Avanzado** todo el arte del motion comic (cientos de imágenes) cuesta **0 créditos** durante el mes, y en 2K, que deja margen para los zooms y el parallax sin perder nitidez en 1080p. Los créditos quedan para video fuera de los 7 días ilimitados o en mayor resolución. Falta verificar en "Detalles" si lo ilimitado se repite cada mes o es solo de la promoción, y si tiene límites de uso justo o colas lentas.

**El piloto en créditos de Dreamina:** ~290 imágenes × 6 + 12 clips × ~45 ≈ **2,300 créditos**. Entra en **Estándar** (3,885), además del día ilimitado de Seedance 2.6.

**A favor de Dreamina:** el video sale entre 4 y 8 veces más barato, y los días ilimitados de Seedance 2.6 permiten concentrar todos los clips en esa ventana.

**En contra / por verificar:**
- **Sin conector con Claude:** la generación es manual en la web. Yo preparo los prompts y la lista de planos; tú generas y descargas.
- **El descuento probablemente es solo del primer mes.** Hay que confirmar el precio de renovación.
- **El precio barato puede depender del método de pago** ("Pagar $X con otros métodos" sale más caro).
- **El ilimitado es a 720p**, así que habría que escalar la resolución para 1080p.
- **Revisar los términos de uso comercial y si las salidas llevan marca de agua.**
- **El contador de la oferta es una táctica de presión:** no decidir con prisa.

### 9.2 OpenRouter: Seedance por API, pago por uso (2026-12-18)

API oficial y automatizable, sin suscripción: se paga solo lo que se genera. Se cobra por tokens (alto × ancho × segundos × 24 / 1024). Los precios "desde" corresponden a la resolución mínima de cada modelo.

| Modelo | Resolución | USD/s | Clip de 5 s (USD) | ~MXN |
|---|---|---|---|---|
| Seedance 2.0 Mini | 480p | $0.034 | $0.17 | ~$3.40 |
| Seedance 2.0 Mini | 720p (estimado) | ~$0.076 | ~$0.38 | ~$7.60 |
| Seedance 2.5 Flash | 480p | $0.067 | $0.34 | ~$6.80 |
| Seedance 2.5 Flash | 720p (estimado) | ~$0.15 | ~$0.76 | ~$15 |
| Seedance 2.5 | 720p (estimado) | ~$0.23 | ~$1.16 | ~$23 |
| Seedance 2.6 | 720p | $0.253 | $1.26 | ~$25 |

**Notas:**
- Latencia: ~3 min por clip (P50), con un solo proveedor (Seed) y disponibilidad del 97.6 % en 3 días. Sirve para procesar por lotes, no para generar en vivo.
- Requiere una cuenta de OpenRouter y una API key. La key va en un archivo `.env` local que **nunca se sube a git**.
- Las imágenes también se pueden generar por API (Nano Banana / GPT Image). Falta confirmar su precio en OpenRouter.

**El piloto por OpenRouter (estimado):** ~24 clips de 720p (Mini/Flash) ≈ $9-18 + ~290 imágenes ≈ $10-15 → **~$20-35 USD en total, sin cuota mensual**.

**Comparación final para el piloto:**

| Opción | Costo del piloto | Automatización | Riesgo |
|---|---|---|---|
| Higgsfield Plus mensual | $39 fijo (luego $49/mes) | ✅ Ya conectado, sin código | Pagas el mes completo aunque sobren créditos |
| OpenRouter (API) | ~$20-35 por uso | ✅ Con el backend que construyo | Hay que escribir el backend; latencia alta |
| Dreamina Avanzado | ~$19 USD promo | ❌ Manual | Renovación incierta; trabajo manual |

## 9.3 ✅ Decisión: camino de costo cero (2026-12-18)

Las suscripciones y el pago por uso resultan prohibitivos para el presupuesto. El proyecto arranca con **$0 en generación**: solo tiempo y herramientas gratuitas.

| Pieza | Fuente gratuita |
|---|---|
| **Arte** | **Ilustraciones de dominio público** de ediciones antiguas (Gustave Doré, Arthur Rackham, John Tenniel, Walter Crane, etc.), disponibles en Wikimedia Commons, Internet Archive y Gutenberg. Libro de dominio público + arte de dominio público = una identidad propia ("clásicos ilustrados animados"). |
| Arte extra (opcional) | Generación en **Google Colab gratis** (GPU T4) con modelos abiertos (SDXL, FLUX schnell) o con las cuotas diarias gratuitas de las plataformas, en uso manual |
| **Animación** | **ffmpeg + Python en la PC**: Ken Burns, parallax 2.5D (capas separadas con eliminación de fondo y mapas de profundidad, hechos en Colab), niebla, partículas, parpadeo de velas, transiciones. Sin video IA. |
| **Voz** | Tu propia voz, o **Piper TTS** (código abierto, corre local en CPU, con voces en español) |
| **Música** | Musopen (grabaciones de clásica con licencia libre), YouTube Audio Library |
| **Montaje** | ffmpeg automatizado con scripts del repo |

> **Actualización:** casi toda esta infraestructura ya existe y está medida desde los proyectos *3.412 Segundos* y *Duelo*: L14, el servidor T440s, ~591 UC de Colab, Real-ESRGAN, Blender 2.5D, Kokoro/Piper, Gemini TTS y el pipeline voz → alinear → componer → empaquetar con fichas. Ver [contexto-recursos-existentes.md](contexto-recursos-existentes.md).

**Piloto propuesto con este enfoque:** *El cuervo* de Edgar Allan Poe.
- **Texto:** la traducción de **Juan Antonio Pérez Bonalde** (1887; m. 1892), de dominio público y la más famosa en español.
- **Arte:** las **26 ilustraciones de Gustave Doré** para *The Raven* (1884; m. 1883), de dominio público.
- Duración: ~6-8 min recitado. Atmósfera gótica ideal para niebla, velas y parallax.

Alternativas con el mismo enfoque: *Don Quijote* con Doré (1863), *Alicia* con Tenniel (1865), cuentos de Andersen o Grimm con Rackham o Crane.

## 10. Preguntas abiertas

- ¿Público objetivo: niños, jóvenes/adultos (terror, gótico) o educativo?
- ¿Idioma: solo español o también inglés?
- ¿Estilo visual: anime, ilustración clásica o acuarela?
- ¿Voz: propia, clonada o sintética?
- ¿Se puede reutilizar algo del pipeline de *3.412 Segundos*?
