#!/usr/bin/env bash
# Prepara AceList y lo abre en el navegador en Linux.
#
# La primera vez crea el entorno virtual (.venv) e instala la aplicación; después
# solo reinstala si cambió pyproject.toml. Aplica las migraciones de la base de
# datos, arranca el servidor en 127.0.0.1 y abre el navegador cuando responde.
# Ctrl+C detiene el servidor.
#
# Uso:
#   ./start.sh
#   ./start.sh --port 8080
#   ./start.sh --no-browser

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_PYTHON="$SCRIPT_DIR/.venv/bin/python"
INSTALL_MARKER="$SCRIPT_DIR/.venv/acelist-installed.txt"

step() {
    printf '\033[36m==>\033[0m %s\n' "$1"
}

find_python() {
    local candidate
    for candidate in python3 python3.14 python3.13 python3.12 python3.11 python; do
        if command -v "$candidate" >/dev/null 2>&1; then
            if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
                printf '%s\n' "$candidate"
                return 0
            fi
        fi
    done
    return 1
}

if [[ ! -x "$VENV_PYTHON" ]]; then
    if ! PYTHON="$(find_python)"; then
        echo "Error: hace falta Python 3.11 o superior." >&2
        exit 1
    fi
    step "Creando el entorno virtual (.venv)"
    if ! "$PYTHON" -m venv .venv; then
        echo "Error: no se pudo crear el entorno virtual. En Debian/Ubuntu/Kubuntu instala python3-venv." >&2
        exit 1
    fi
fi

wanted="$("$VENV_PYTHON" -c 'import hashlib, pathlib; print(hashlib.sha256(pathlib.Path("pyproject.toml").read_bytes()).hexdigest())')"
installed=""
if [[ -f "$INSTALL_MARKER" ]]; then
    installed="$(tr -d '[:space:]' < "$INSTALL_MARKER")"
fi

if [[ "$installed" != "$wanted" ]]; then
    step "Instalando AceList y sus dependencias"
    "$VENV_PYTHON" -m pip install --disable-pip-version-check --quiet --editable .
    printf '%s\n' "$wanted" > "$INSTALL_MARKER"
fi

extra_args=()
if [[ -n "${ACELIST_PORT:-}" ]]; then
    has_port=0
    for arg in "$@"; do
        case "$arg" in
            --port|--port=*) has_port=1 ;;
        esac
    done
    if [[ "$has_port" -eq 0 ]]; then
        extra_args+=(--port "$ACELIST_PORT")
    fi
fi

exec "$VENV_PYTHON" -m app.launcher "${extra_args[@]}" "$@"
