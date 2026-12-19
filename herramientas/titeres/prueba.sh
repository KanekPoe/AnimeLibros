#!/usr/bin/env bash
# Prueba corta de una escena de títeres, de punta a punta:
#   recortar piezas → armar y renderizar en Blender → acabado de animar.py → audio de la mezcla
#
#   bash herramientas/titeres/prueba.sh el_cuervo i003 [final|borrador]
# Requiere haber corrido antes producir.sh (voz y mezcla) e instalar_blender.sh.
set -euo pipefail
source "$(dirname "$0")/../entorno.sh"
libro=${1:?libro}; lam=${2:?lámina}; calidad=${3:-final}
L="$ANIMALIBROS_DATOS/libros/$libro"; H="$ANIMALIBROS_REPO/herramientas"
ESC="$ANIMALIBROS_REPO/libros/$libro/escenas/$lam.json"
BL=${BLENDER:-/opt/blender/blender}
read a b < <("$ANIMALIBROS_PY" -c "import json;t=json.load(open('$ESC'))['tramo'];print(*t)")
reloj() { local t0=$SECONDS; "$@"; echo "  ⏱ $(( SECONDS - t0 )) s"; }
echo "== recortar";  reloj "$ANIMALIBROS_PY" "$H/titeres/recortar.py" --libro "$L" --escena "$ESC"
echo "== blender";   reloj "$BL" -b --factory-startup -P "$H/titeres/escena_blender.py" -- "$L/titeres/$lam" 2>&1 \
                       | grep -E "animación|RENDER|Error|Traceback" || true
echo "== acabado";   reloj "$ANIMALIBROS_PY" "$H/animar.py" --libro "$L" --calidad "$calidad" --tramo "$a,$b" --procesos "$(nproc)"
dir=$([ "$calidad" = final ] && echo final || echo borrador)
v="$L/render/$dir/tramo_${a%.0}_${b%.0}_sin_audio.mp4"; [ -f "$v" ] || v=$(ls -t "$L/render/$dir"/tramo_*_sin_audio.mp4 | head -1)
out="$L/master/prueba_${lam}_${calidad}.mp4"; mkdir -p "$L/master"
ffmpeg -loglevel error -y -i "$v" -ss "$a" -to "$b" -i "$L/audio/mezcla.wav" -map 0:v -map 1:a \
  -c:v copy -c:a aac -b:a 192k -shortest -movflags +faststart "$out"
echo "listo: $out"
