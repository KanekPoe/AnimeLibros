#!/usr/bin/env bash
# Prepara un equipo nuevo para correr el pipeline (probado en el entorno en la nube
# de Claude Code: Ubuntu, Python 3.13, ffmpeg 6.1, 4 núcleos, sin GPU).
# Es idempotente: lo que ya está descargado y verificado no se vuelve a bajar.
#
#   bash herramientas/preparar_entorno.sh            # venv + modelos de voz
#   bash herramientas/preparar_entorno.sh el_cuervo  # además, las fuentes de ese libro
set -euo pipefail
source "$(dirname "$0")/entorno.sh"
cd "$ANIMALIBROS_REPO"

need() { command -v "$1" >/dev/null || { echo "falta $1 ($2)"; exit 1; }; }
need ffmpeg "apt-get install -y ffmpeg"
need python3 "Python 3.10 o más nuevo"
[ -f /usr/share/fonts/truetype/freefont/FreeSerif.ttf ] || { echo "falta FreeSerif: apt-get install -y fonts-freefont-ttf"; exit 1; }

# 1. venv
if [ ! -x "$ANIMALIBROS_PY" ]; then
  python3 -m venv "$(dirname "$(dirname "$ANIMALIBROS_PY")")"
fi
"$ANIMALIBROS_PY" -m pip install -q -r herramientas/requisitos.txt

# 2. descargas verificadas por sha256
bajar() {  # url destino sha256
  local url=$1 dst=$2 sha=$3
  if [ -f "$dst" ] && echo "$sha  $dst" | sha256sum -c --status; then return; fi
  mkdir -p "$(dirname "$dst")"
  echo "descargando $(basename "$dst")"
  curl -sSLf --retry 3 -o "$dst.part" "$url"
  echo "$sha  $dst.part" | sha256sum -c --status || { echo "sha256 no coincide: $url"; rm -f "$dst.part"; exit 1; }
  mv "$dst.part" "$dst"
}

K=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
bajar $K/kokoro-v1.0.onnx "$ANIMALIBROS_MODELOS_VOZ/kokoro/kokoro-v1.0.onnx" 7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5
bajar $K/voices-v1.0.bin  "$ANIMALIBROS_MODELOS_VOZ/kokoro/voices-v1.0.bin"  bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d

# 3. fuentes de un libro (opcional)
libro=${1:-}
case "$libro" in
  "") ;;
  el_cuervo)
    D="$ANIMALIBROS_DATOS/libros/el_cuervo"; DL="$ANIMALIBROS_DATOS/descargas"
    bajar https://www.gutenberg.org/cache/epub/25807/pg25807.txt "$DL/25807.txt" d0f38ff5027c3c78b860d96d5b7e59112ec7219c06a7d47b171c95e690e9b341
    bajar https://www.gutenberg.org/files/17192/17192-h.zip "$DL/17192-h.zip" 7d63c6f773f3a8fefca7aa233f780c6eae4ebb454e307528bd0e8c900fcf14fb
    mkdir -p "$D/fuente/texto" "$D/fuente/ilustraciones"
    cp "$DL/25807.txt" "$D/fuente/texto/"
    unzip -qoj "$DL/17192-h.zip" '17192-h/images/i0*.jpg' -d "$D/fuente/ilustraciones"
    ;;
  *) echo "no sé descargar las fuentes de '$libro'"; exit 1 ;;
esac
if [ -n "$libro" ]; then
  # el texto anotado vive en git; se copia al almacén en cada corrida
  cp "libros/$libro/poema.txt" "$ANIMALIBROS_DATOS/libros/$libro/fuente/texto/poema.txt"
  echo "listo: $ANIMALIBROS_DATOS/libros/$libro"
fi
echo "entorno listo ($ANIMALIBROS_PY)"
