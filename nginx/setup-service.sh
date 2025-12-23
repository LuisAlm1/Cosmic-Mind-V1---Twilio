#!/bin/bash
#
# Script para configurar CosmicMind como servicio systemd
#

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Verificar root
if [[ $EUID -ne 0 ]]; then
   print_error "Este script debe ejecutarse como root (usa sudo)"
   exit 1
fi

print_info "Configurando CosmicMind como servicio systemd..."

# Obtener el usuario actual (quien ejecutó sudo)
ACTUAL_USER=${SUDO_USER:-$USER}
print_info "Usuario detectado: $ACTUAL_USER"

# Directorio del script
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(dirname "$SCRIPT_DIR")"

print_info "Directorio de aplicación: $APP_DIR"

# Verificar que existe el virtual environment
if [[ ! -f "$APP_DIR/venv/bin/hypercorn" ]]; then
    print_error "No se encontró Hypercorn en el virtual environment"
    print_info "Instalando dependencias..."

    cd "$APP_DIR"

    # Crear venv si no existe
    if [[ ! -d "venv" ]]; then
        print_info "Creando virtual environment..."
        sudo -u "$ACTUAL_USER" python3 -m venv venv
    fi

    # Instalar dependencias
    print_info "Instalando dependencias de requirements.txt..."
    sudo -u "$ACTUAL_USER" venv/bin/pip install -r requirements.txt
fi

# Verificar que existe .env
if [[ ! -f "$APP_DIR/.env" ]]; then
    print_warning "No se encontró archivo .env"
    print_warning "Crea un archivo .env con las variables de entorno necesarias"
    print_warning "Puedes ver un ejemplo en el README.md"
fi

# Copiar y personalizar el archivo de servicio
SERVICE_FILE="/etc/systemd/system/cosmicmind.service"
print_info "Creando archivo de servicio en $SERVICE_FILE..."

# Reemplazar placeholder con usuario real
sed "s/USER_PLACEHOLDER/$ACTUAL_USER/g" "$SCRIPT_DIR/cosmicmind.service" > "$SERVICE_FILE"

# Recargar systemd
print_info "Recargando systemd..."
systemctl daemon-reload

# Habilitar el servicio
print_info "Habilitando servicio..."
systemctl enable cosmicmind

# Preguntar si iniciar ahora
read -p "¿Deseas iniciar el servicio ahora? (s/n): " START_NOW

if [[ "$START_NOW" =~ ^[Ss]$ ]]; then
    print_info "Iniciando servicio..."
    systemctl start cosmicmind

    sleep 2

    # Verificar estado
    if systemctl is-active --quiet cosmicmind; then
        print_info "✓ Servicio iniciado correctamente"
        systemctl status cosmicmind --no-pager
    else
        print_error "✗ Error al iniciar el servicio"
        journalctl -u cosmicmind -n 50 --no-pager
        exit 1
    fi
else
    print_info "Servicio configurado pero no iniciado"
    print_info "Para iniciarlo manualmente: sudo systemctl start cosmicmind"
fi

echo ""
print_info "================================"
print_info "Servicio configurado"
print_info "================================"
echo ""
echo "Comandos útiles:"
echo "  - Iniciar:    sudo systemctl start cosmicmind"
echo "  - Detener:    sudo systemctl stop cosmicmind"
echo "  - Reiniciar:  sudo systemctl restart cosmicmind"
echo "  - Estado:     sudo systemctl status cosmicmind"
echo "  - Logs:       sudo journalctl -u cosmicmind -f"
echo ""
print_info "El servicio se iniciará automáticamente al reiniciar el sistema"
echo ""
