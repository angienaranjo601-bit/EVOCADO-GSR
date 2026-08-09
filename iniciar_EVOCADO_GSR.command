#!/bin/bash
# EVOCADO GSR v1.0.0 - iniciador para macOS

set -u

SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)" || exit 1
cd "$SCRIPT_DIR" || exit 1

pause_and_exit() {
    local exit_code="${1:-1}"
    echo ""
    read -r -p "Presiona Enter para cerrar..." _
    exit "$exit_code"
}

echo "============================================"
echo "   EVOCADO GSR v1.0.0 - Análisis EDA/Pulso"
echo "============================================"
echo ""

EVOCADO_PYTHON="${EVOCADO_PYTHON:-python3}"
if ! command -v "$EVOCADO_PYTHON" >/dev/null 2>&1; then
    echo "ERROR: no se encontró Python 3."
    echo "Instálalo desde https://www.python.org/downloads/"
    pause_and_exit 1
fi

echo "Python: $($EVOCADO_PYTHON --version)"

VENV_DIR="$SCRIPT_DIR/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"

if [ ! -x "$VENV_PYTHON" ]; then
    echo "Creando entorno virtual aislado en .venv..."
    if ! "$EVOCADO_PYTHON" -m venv "$VENV_DIR"; then
        echo "ERROR: no se pudo crear el entorno virtual."
        pause_and_exit 1
    fi
fi

if [ ! -f "$SCRIPT_DIR/requirements.txt" ]; then
    echo "ERROR: falta requirements.txt."
    pause_and_exit 1
fi

if ! "$VENV_PYTHON" -c \
    "import numpy, scipy, pandas, matplotlib, PyQt5, openpyxl" \
    >/dev/null 2>&1; then
    echo "Instalando dependencias verificadas..."
    export PIP_DISABLE_PIP_VERSION_CHECK=1
    if ! "$VENV_PYTHON" -m pip install -r "$SCRIPT_DIR/requirements.txt"; then
        echo "ERROR: no se pudieron instalar las dependencias."
        echo "Comprueba tu conexión a internet y vuelve a intentarlo."
        pause_and_exit 1
    fi
fi

echo ""
echo "Iniciando EVOCADO GSR..."
"$VENV_PYTHON" "$SCRIPT_DIR/evocado_gsr_app.py"
APP_STATUS=$?

echo ""
if [ "$APP_STATUS" -eq 0 ]; then
    echo "Aplicación cerrada correctamente."
else
    echo "La aplicación terminó con código de error $APP_STATUS."
    pause_and_exit "$APP_STATUS"
fi

exit 0
