#!/bin/bash
#
# Script para iniciar CosmicMind sin systemd
# Uso: ./start.sh
#

# Colores para output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${GREEN}[INFO]${NC} Iniciando CosmicMind..."

# Ir al directorio del proyecto
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Verificar que existe el virtual environment
if [[ ! -f "venv/bin/hypercorn" ]]; then
    echo -e "${RED}[ERROR]${NC} Virtual environment no encontrado"
    echo "Ejecuta primero: python3 -m venv venv && venv/bin/pip install -r requirements.txt"
    exit 1
fi

# Verificar que existe .env
if [[ ! -f ".env" ]]; then
    echo -e "${YELLOW}[WARN]${NC} Archivo .env no encontrado"
    echo "Asegúrate de crear un archivo .env con las variables necesarias"
fi

# Verificar que el puerto 5000 está libre
if lsof -i :5000 >/dev/null 2>&1; then
    echo -e "${YELLOW}[WARN]${NC} El puerto 5000 ya está en uso"
    echo "¿Deseas detener el proceso existente? (s/n)"
    read -r response
    if [[ "$response" =~ ^[Ss]$ ]]; then
        PID=$(lsof -ti :5000)
        kill -9 $PID
        echo -e "${GREEN}[INFO]${NC} Proceso detenido"
        sleep 1
    else
        echo "Saliendo..."
        exit 1
    fi
fi

# Cargar variables de entorno
if [[ -f ".env" ]]; then
    set -a
    source .env
    set +a
    echo -e "${GREEN}[INFO]${NC} Variables de entorno cargadas desde .env"
fi

# Iniciar la aplicación con Hypercorn
echo -e "${GREEN}[INFO]${NC} Iniciando servidor en http://127.0.0.1:5000"
echo -e "${GREEN}[INFO]${NC} Presiona Ctrl+C para detener"
echo ""

# Ejecutar con logs bonitos
venv/bin/hypercorn main:app \
    --bind 127.0.0.1:5000 \
    --workers 4 \
    --worker-class asyncio \
    --access-logfile - \
    --error-logfile - \
    --log-level info
