#!/bin/bash
#
# Script para iniciar CosmicMind en segundo plano (sin systemd)
# Uso: ./start-daemon.sh
#

# Colores
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${GREEN}[INFO]${NC} Iniciando CosmicMind en segundo plano..."

# Directorio del script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Archivo PID
PID_FILE="$SCRIPT_DIR/cosmicmind.pid"
LOG_FILE="$SCRIPT_DIR/logs/cosmicmind.log"

# Crear directorio de logs
mkdir -p logs

# Verificar virtual environment
if [[ ! -f "venv/bin/hypercorn" ]]; then
    echo -e "${RED}[ERROR]${NC} Virtual environment no encontrado"
    echo "Ejecuta primero: python3 -m venv venv && venv/bin/pip install -r requirements.txt"
    exit 1
fi

# Verificar si ya está corriendo
if [[ -f "$PID_FILE" ]]; then
    OLD_PID=$(cat "$PID_FILE")
    if ps -p "$OLD_PID" > /dev/null 2>&1; then
        echo -e "${YELLOW}[WARN]${NC} CosmicMind ya está corriendo (PID: $OLD_PID)"
        echo "Para detenerlo: ./stop-daemon.sh"
        exit 1
    else
        rm "$PID_FILE"
    fi
fi

# Cargar variables de entorno
if [[ -f ".env" ]]; then
    set -a
    source .env
    set +a
    echo -e "${GREEN}[INFO]${NC} Variables de entorno cargadas"
fi

# Iniciar en segundo plano
nohup venv/bin/hypercorn main:app \
    --bind 127.0.0.1:5000 \
    --workers 4 \
    --worker-class asyncio \
    --access-logfile "$LOG_FILE" \
    --error-logfile "$LOG_FILE" \
    --log-level info \
    > "$LOG_FILE" 2>&1 &

# Guardar PID
echo $! > "$PID_FILE"

sleep 2

# Verificar que inició correctamente
if ps -p $(cat "$PID_FILE") > /dev/null 2>&1; then
    echo -e "${GREEN}[INFO]${NC} ✓ CosmicMind iniciado correctamente"
    echo "  PID: $(cat $PID_FILE)"
    echo "  Puerto: 5000"
    echo "  Logs: $LOG_FILE"
    echo ""
    echo "Comandos útiles:"
    echo "  Ver logs:   tail -f $LOG_FILE"
    echo "  Detener:    ./stop-daemon.sh"
    echo "  Estado:     ./status.sh"
else
    echo -e "${RED}[ERROR]${NC} No se pudo iniciar CosmicMind"
    echo "Revisa los logs: cat $LOG_FILE"
    rm -f "$PID_FILE"
    exit 1
fi
