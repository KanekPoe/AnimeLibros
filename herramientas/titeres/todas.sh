#!/usr/bin/env bash
# Recorta y renderiza en Blender todas las escenas de títeres de un libro.
#   bash herramientas/titeres/todas.sh el_cuervo [i003 i004 ...]
# Salta las láminas cuyo render ya está completo y es más nuevo que su escena JSON.
set -euo pipefail
source "$(dirname "$0")/../entorno.sh"
libro=${1:?libro}; shift || true
L="$ANIMALIBROS_DATOS/libros/$libro"; H="$ANIMALIBROS_REPO/herramientas"
BL=${BLENDER:-/opt/blender/blender}
escenas=("$@"); [ ${#escenas[@]} -gt 0 ] || escenas=($(ls "$ANIMALIBROS_REPO/libros/$libro/escenas/" | sed 's/\.json$//'))
for lam in "${escenas[@]}"; do
  esc="$ANIMALIBROS_REPO/libros/$libro/escenas/$lam.json"; meta="$L/titeres/$lam/render/meta.json"
  if [ -f "$meta" ] && [ "$meta" -nt "$esc" ] && [ "$meta" -nt "$H/titeres/escena_blender.py" ]; then echo "$lam: ya renderizada"; continue; fi
  rm -rf "$L/titeres/$lam/render"
  "$ANIMALIBROS_PY" "$H/titeres/recortar.py" --libro "$L" --escena "$esc"
  "$BL" -b --factory-startup -P "$H/titeres/escena_blender.py" -- "$L/titeres/$lam" 2>&1 | grep -E "animación|RENDER|Error|Traceback" || true
done
