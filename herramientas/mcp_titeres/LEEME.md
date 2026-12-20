# Servidor MCP de títeres (Fase 6)

Un servidor MCP (stdio) con cinco herramientas que actúan sobre los JSON de escena
(`libros/<capítulo>/escenas/<lámina>.json`). `capitulo` es el nombre del libro (`el_cuervo`).

| herramienta | qué hace |
|---|---|
| `anima_lamina(capitulo, lamina, vista_previa)` | recorta si hace falta, renderiza con el compositor, revisa (no vacía, piezas visibles) y actualiza `revision/<capítulo>/`; con vista previa devuelve el primer cuadro y el de en medio |
| `cambia_luz(capitulo, lamina, parametros)` | cambia, agrega o quita una luz: `{"indice", "accion": cambiar/agregar/quitar, tipo, zonas, halo, fuerza, claro, halo_peso}` |
| `recorta_de_nuevo(capitulo, lamina, pieza, prompt)` | guarda `prompt_recorte` y vuelve a recortar con IA (`recortar_ia`); el resultado queda en `titeres_ia/`, aparte de producción |
| `hoja_de_contacto(capitulo)` | arma la hoja de contacto desde el último reporte y la devuelve como imagen |
| `estado_render(capitulo)` | por lámina: escena válida, recorte y render al día, revisión, paralaje; y los videos publicados |

Reglas:
- Nunca se ejecuta código suelto: cada herramienta llama a una función del pipeline.
- Solo se escriben JSON de escena, con los campos permitidos.
- Antes de guardar, todo cambio se valida contra el esquema (`titeres.escena.validar`).
- Se escribe en un temporal que luego se renombra (atómico): si no valida, el archivo queda igual.
- Los nombres de capítulo y lámina se limitan a `[a-z0-9_-]`, así que no se puede salir de `libros/`.

Arranque: Claude Code lo toma solo de `.mcp.json` en la raíz del repo, y pide aprobarlo la
primera vez. A mano:

```bash
bash herramientas/mcp_titeres/arrancar.sh      # usa entorno.sh y $ANIMALIBROS_PY
```

Pide `mcp>=2` (requisitos.txt). Las pruebas están en `titeres/pruebas/test_mcp.py`.
