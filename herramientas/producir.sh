#!/usr/bin/env bash
# Corre el pipeline completo de un libro: voz → mezcla → animación → paquete.
#
#   bash herramientas/producir.sh el_cuervo borrador   # 960x540 @ 12 fps (prototipo)
#   bash herramientas/producir.sh el_cuervo final      # 1920x1080 @ 24 fps (producción)
#
# Variables opcionales: PROCESOS (núcleos para animar; por defecto, todos);
# TITERES=0 para no usar las escenas de títeres en Blender (herramientas/titeres/).
set -euo pipefail
source "$(dirname "$0")/entorno.sh"
libro=${1:?libro}; calidad=${2:-borrador}
L="$ANIMALIBROS_DATOS/libros/$libro"
H="$ANIMALIBROS_REPO/herramientas"
PY="$ANIMALIBROS_PY"
[ -d "$L/fuente/ilustraciones" ] || bash "$H/preparar_entorno.sh" "$libro"
cp "$ANIMALIBROS_REPO/libros/$libro/poema.txt" "$L/fuente/texto/poema.txt"
reloj() { local t0=$SECONDS; "$@"; echo "  ⏱ $(( SECONDS - t0 )) s"; }
echo "== voz";        reloj "$PY" "$H/voz.py" --libro "$L"
echo "== mezcla";     reloj "$PY" "$H/mezcla.py" --libro "$L"
if [ -d "$ANIMALIBROS_REPO/libros/$libro/escenas" ] && [ -x "${BLENDER:-/opt/blender/blender}" ] && [ "${TITERES:-1}" = 1 ]; then
  echo "== títeres (Blender)"; reloj bash "$H/titeres/todas.sh" "$libro"
fi
echo "== animación";  reloj "$PY" "$H/animar.py" --libro "$L" --calidad "$calidad" --procesos "${PROCESOS:-$(nproc)}"
echo "== paquete";    reloj "$PY" "$H/empaquetar.py" --libro "$L" --calidad "$calidad"
