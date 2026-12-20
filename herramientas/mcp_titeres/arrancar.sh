#!/usr/bin/env bash
# Arranca el servidor MCP de títeres (stdio) con las rutas y el Python del proyecto.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/entorno.sh"
cd "$ANIMALIBROS_REPO/herramientas"
exec "$ANIMALIBROS_PY" -m mcp_titeres
