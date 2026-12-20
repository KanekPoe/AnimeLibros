#!/usr/bin/env bash
# Corre el pipeline completo de un libro: voz → mezcla → animación → paquete.
#
#   bash herramientas/producir.sh el_cuervo borrador   # 960x540 @ 12 fps (prototipo)
#   bash herramientas/producir.sh el_cuervo final      # 1920x1080 @ 24 fps (producción)
#   bash herramientas/producir.sh el_cuervo final --motor blender   # títeres con Blender (respaldo)
#
# Los títeres se hacen con el compositor 2D (python -m titeres); Blender queda de respaldo
# con --motor blender hasta que se hayan producido dos capítulos sin problemas.
# Variables opcionales: PROCESOS (núcleos; por defecto, todos); TITERES=0 para no usar
# las escenas de títeres; TITERES_FORZAR=1 para renderizarlas aunque estén al día.
set -euo pipefail
source "$(dirname "$0")/entorno.sh"
libro=${1:?libro}; calidad=${2:-borrador}
motor=titeres
if [ "${3:-}" = "--motor" ]; then motor=${4:?falta el motor: titeres o blender}; fi
case "$motor" in titeres|blender) ;; *) echo "motor desconocido: $motor (titeres o blender)" >&2; exit 2;; esac
L="$ANIMALIBROS_DATOS/libros/$libro"
H="$ANIMALIBROS_REPO/herramientas"
PY="$ANIMALIBROS_PY"
[ -d "$L/fuente/ilustraciones" ] || bash "$H/preparar_entorno.sh" "$libro"
cp "$ANIMALIBROS_REPO/libros/$libro/poema.txt" "$L/fuente/texto/poema.txt"
reloj() { local t0=$SECONDS; "$@"; echo "  ⏱ $(( SECONDS - t0 )) s"; }
echo "== voz";        reloj "$PY" "$H/voz.py" --libro "$L"
echo "== mezcla";     reloj "$PY" "$H/mezcla.py" --libro "$L"
if [ -d "$ANIMALIBROS_REPO/libros/$libro/escenas" ] && [ "${TITERES:-1}" = 1 ]; then
  echo "== títeres ($motor)"
  forzar=(); [ "${TITERES_FORZAR:-0}" = 1 ] && forzar=(--forzar)
  # una lámina que falla se avisa en revision/<libro>/reporte.json y no frena el resto
  ( cd "$H" && reloj "$PY" -m titeres todas "$libro" --motor "$motor" --procesos "${PROCESOS:-$(nproc)}" "${forzar[@]}" ) || \
    echo "  ⚠ hubo láminas con error: ver revision/$libro/reporte.json (se usan estáticas)"
  # planos de profundidad solo para las escenas que piden «profundidad»; si falta el modelo, sin paralaje
  ( cd "$H" && "$PY" -m profundidad "$libro" ) || echo "  ⚠ sin planos de profundidad (ver herramientas/profundidad/LEEME.md)"
fi
echo "== animación";  reloj "$PY" "$H/animar.py" --libro "$L" --calidad "$calidad" --procesos "${PROCESOS:-$(nproc)}"
echo "== paquete";    reloj "$PY" "$H/empaquetar.py" --libro "$L" --calidad "$calidad"
