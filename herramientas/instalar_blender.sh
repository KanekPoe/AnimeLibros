#!/usr/bin/env bash
# Instala Blender 4.5.16 LTS (la misma versión que la T440s) en un equipo Linux sin
# pantalla ni GPU, como el entorno en la nube de Claude Code. Idempotente.
#   bash herramientas/instalar_blender.sh       # queda en /opt/blender/blender
# Render sin pantalla:  /opt/blender/blender -b archivo.blend -P script.py
# Los avisos "EGL_BAD_MATCH" son normales sin GPU: Workbench y Cycles renderizan igual.
set -euo pipefail
V=4.5.16; B=blender-$V-linux-x64; DEST=${BLENDER_DIR:-/opt}
SHA=23432b064977908beb1ab4b7f32f024e7331105c875c187dce002aff84b10c11
if [ ! -x "$DEST/$B/blender" ]; then
  # bibliotecas gráficas por software (Mesa/EGL) que Blender necesita aunque no haya pantalla
  if command -v apt-get >/dev/null && [ "$(id -u)" = 0 ]; then
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq libegl1 libgl1 libgl1-mesa-dri libxkbcommon0 \
      libxi6 libxrender1 libxxf86vm1 libxfixes3 libsm6 libice6 >/dev/null
  fi
  tmp=$(mktemp -d)
  curl -sSLf --retry 3 -o "$tmp/$B.tar.xz" "https://download.blender.org/release/Blender${V%.*}/$B.tar.xz"
  echo "$SHA  $tmp/$B.tar.xz" | sha256sum -c --status || { echo "sha256 de Blender no coincide"; exit 1; }
  tar xf "$tmp/$B.tar.xz" -C "$DEST"; rm -rf "$tmp"
fi
ln -sfn "$DEST/$B" "$DEST/blender"
"$DEST/blender/blender" --version | head -1
