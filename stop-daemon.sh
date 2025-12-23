#!/bin/bash
#
# Script para detener CosmicMind que está corriendo en segundo plano
# Uso: ./stop-daemon.sh
#

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$SCRIPT_DIR/cosmicmind.pid"

if [[ ! -f "$PID_FILE" ]]; then
    echo -e "${YELLOW}[WARN]${NC} CosmicMind no está corriendo (no se encontró archivo PID)"
    exit 1
fi

PID=$(cat "$PID_FILE")

if ps -p "$PID" > /dev/null 2>&1; then
    echo -e "${GREEN}[INFO]${NC} Deteniendo CosmicMind (PID: $PID)..."
    kill "$PID"

    # Esperar a que termine
    for i in {1..10}; do
        if ! ps -p "$PID" > /dev/null 2>&1; then
            echo -e "${GREEN}[INFO]${NC} ✓ CosmicMind detenido correctamente"
            rm "$PID_FILE"
            exit 0
        fi
        sleep 1
    done

    # Si no se detuvo, forzar
    echo -e "${YELLOW}[WARN]${NC} Forzando detención..."
    kill -9 "$PID"
    rm "$PID_FILE"
    echo -e "${GREEN}[INFO]${NC} ✓ CosmicMind detenido (forzado)"
else
    echo -e "${YELLOW}[WARN]${NC} El proceso no existe (PID: $PID)"
    rm "$PID_FILE"
fi
