#!/bin/bash
#
# Script para ver el estado de CosmicMind
# Uso: ./status.sh
#

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$SCRIPT_DIR/cosmicmind.pid"

echo "Estado de CosmicMind"
echo "===================="
echo ""

# Verificar archivo PID
if [[ -f "$PID_FILE" ]]; then
    PID=$(cat "$PID_FILE")

    if ps -p "$PID" > /dev/null 2>&1; then
        echo -e "${GREEN}Estado:${NC} ✓ Corriendo"
        echo -e "${GREEN}PID:${NC}    $PID"

        # Memoria y CPU
        PS_INFO=$(ps -p "$PID" -o %cpu,%mem,etime,cmd --no-headers)
        CPU=$(echo "$PS_INFO" | awk '{print $1}')
        MEM=$(echo "$PS_INFO" | awk '{print $2}')
        TIME=$(echo "$PS_INFO" | awk '{print $3}')

        echo -e "${GREEN}CPU:${NC}    ${CPU}%"
        echo -e "${GREEN}MEM:${NC}    ${MEM}%"
        echo -e "${GREEN}Tiempo:${NC} $TIME"
    else
        echo -e "${RED}Estado:${NC} ✗ No está corriendo (PID obsoleto: $PID)"
        echo ""
        echo "El archivo PID existe pero el proceso no."
        echo "Limpia con: rm $PID_FILE"
    fi
else
    echo -e "${YELLOW}Estado:${NC} ✗ No está corriendo"
fi

echo ""

# Verificar puerto 5000
if lsof -i :5000 >/dev/null 2>&1; then
    PORT_PID=$(lsof -ti :5000)
    echo -e "${GREEN}Puerto 5000:${NC} En uso por PID $PORT_PID"
else
    echo -e "${YELLOW}Puerto 5000:${NC} Disponible"
fi

echo ""

# Verificar Nginx
if systemctl is-active --quiet nginx 2>/dev/null; then
    echo -e "${GREEN}Nginx:${NC} ✓ Activo"
elif pgrep nginx >/dev/null; then
    echo -e "${GREEN}Nginx:${NC} ✓ Corriendo (sin systemd)"
else
    echo -e "${YELLOW}Nginx:${NC} ✗ No está corriendo"
fi

echo ""
echo "Logs en: $SCRIPT_DIR/logs/cosmicmind.log"
echo ""
