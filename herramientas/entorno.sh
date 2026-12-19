# Variables del proyecto. Uso: source herramientas/entorno.sh
# En la T440s se respetan las rutas de /mnt/contenido; en cualquier otro equipo
# todo vive en <repo>/datos (ignorado por git) y el venv en <repo>/.venv.
_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -d /mnt/contenido/animalibros ]; then
  : "${ANIMALIBROS_DATOS:=/mnt/contenido/animalibros}"
  : "${ANIMALIBROS_MODELOS_VOZ:=/mnt/contenido/modelos_voz}"
else
  : "${ANIMALIBROS_DATOS:=$_REPO/datos}"
  : "${ANIMALIBROS_MODELOS_VOZ:=$_REPO/datos/modelos_voz}"
fi
: "${ANIMALIBROS_PY:=$_REPO/.venv/bin/python}"
export ANIMALIBROS_DATOS ANIMALIBROS_MODELOS_VOZ ANIMALIBROS_PY
export ANIMALIBROS_REPO="$_REPO"
unset _REPO
