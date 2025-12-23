#!/bin/bash
#
# Script de instalación de Nginx para CosmicMind
# Este script automatiza la configuración de Nginx para webhooks
#

set -e  # Salir si hay errores

# Colores para output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Función para imprimir mensajes
print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Verificar que se ejecuta como root
if [[ $EUID -ne 0 ]]; then
   print_error "Este script debe ejecutarse como root (usa sudo)"
   exit 1
fi

print_info "Iniciando instalación de Nginx para CosmicMind..."

# 1. Preguntar por el dominio
read -p "Ingresa tu dominio (ej: ejemplo.com): " DOMAIN
if [[ -z "$DOMAIN" ]]; then
    print_error "Debes ingresar un dominio"
    exit 1
fi

print_info "Dominio configurado: $DOMAIN"

# 2. Instalar Nginx si no está instalado
if ! command -v nginx &> /dev/null; then
    print_info "Nginx no encontrado. Instalando..."
    apt update
    apt install -y nginx
else
    print_info "Nginx ya está instalado"
fi

# 3. Instalar Certbot si no está instalado
if ! command -v certbot &> /dev/null; then
    print_info "Certbot no encontrado. Instalando..."
    apt install -y certbot python3-certbot-nginx
else
    print_info "Certbot ya está instalado"
fi

# 4. Copiar configuración temporal (sin SSL)
print_info "Copiando configuración de Nginx..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="/etc/nginx/sites-available/cosmicmind"

# Crear configuración temporal sin SSL para obtener certificado
cat > "$CONFIG_FILE" <<EOF
# CosmicMind - Nginx Configuration (Temporary - Pre-SSL)

limit_req_zone \$binary_remote_addr zone=general:10m rate=10r/s;
limit_req_zone \$binary_remote_addr zone=webhooks:10m rate=30r/s;

upstream cosmicmind_backend {
    server 127.0.0.1:5000;
    keepalive 64;
}

server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN www.$DOMAIN;

    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
    }

    location / {
        limit_req zone=general burst=10 nodelay;
        proxy_pass http://cosmicmind_backend;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
EOF

# 5. Crear enlace simbólico
print_info "Activando sitio..."
ln -sf "$CONFIG_FILE" /etc/nginx/sites-enabled/cosmicmind

# 6. Eliminar configuración default si existe
if [[ -f /etc/nginx/sites-enabled/default ]]; then
    print_warning "Desactivando configuración default de Nginx"
    rm -f /etc/nginx/sites-enabled/default
fi

# 7. Verificar configuración
print_info "Verificando configuración de Nginx..."
if nginx -t; then
    print_info "Configuración válida"
else
    print_error "Error en la configuración de Nginx"
    exit 1
fi

# 8. Reiniciar Nginx
print_info "Reiniciando Nginx..."
systemctl restart nginx
systemctl enable nginx

# 9. Crear directorio para certbot
mkdir -p /var/www/certbot

# 10. Obtener certificado SSL
print_info "Obteniendo certificado SSL de Let's Encrypt..."
read -p "¿Deseas obtener el certificado SSL ahora? (s/n): " GET_SSL

if [[ "$GET_SSL" =~ ^[Ss]$ ]]; then
    read -p "Ingresa tu email para Let's Encrypt: " EMAIL
    if [[ -z "$EMAIL" ]]; then
        print_warning "Email no proporcionado. Saltando obtención de SSL"
    else
        certbot --nginx -d "$DOMAIN" -d "www.$DOMAIN" --non-interactive --agree-tos --email "$EMAIL"

        if [[ $? -eq 0 ]]; then
            print_info "Certificado SSL obtenido exitosamente"

            # Ahora copiar la configuración completa con SSL
            cp "$SCRIPT_DIR/cosmicmind.conf" "$CONFIG_FILE"
            sed -i "s/tu-dominio\.com/$DOMAIN/g" "$CONFIG_FILE"

            # Verificar y recargar
            if nginx -t; then
                systemctl reload nginx
                print_info "Configuración completa aplicada con SSL"
            fi
        else
            print_warning "No se pudo obtener el certificado SSL. Continuando sin SSL."
        fi
    fi
else
    print_warning "Saltando obtención de SSL. Puedes obtenerlo después con:"
    echo "sudo certbot --nginx -d $DOMAIN -d www.$DOMAIN"
fi

# 11. Verificar que la aplicación esté corriendo
print_info "Verificando que la aplicación esté corriendo en puerto 5000..."
if lsof -i :5000 >/dev/null 2>&1; then
    print_info "✓ Aplicación corriendo en puerto 5000"
else
    print_warning "✗ No se detecta aplicación en puerto 5000"
    print_warning "Asegúrate de iniciar tu aplicación antes de usar los webhooks"
fi

# 12. Mostrar resumen
echo ""
print_info "================================"
print_info "Instalación completada"
print_info "================================"
echo ""
echo "Configuración:"
echo "  - Dominio: $DOMAIN"
echo "  - Archivo de config: $CONFIG_FILE"
echo "  - Logs: /var/log/nginx/cosmicmind_*.log"
echo ""
echo "URLs de webhooks:"
echo "  - Stripe: https://$DOMAIN/stripe-webhook"
echo "  - Twilio: https://$DOMAIN/twilio-externo"
echo ""
echo "Próximos pasos:"
echo "  1. Configura los webhooks en Stripe y Twilio con las URLs de arriba"
echo "  2. Asegúrate de que tu aplicación esté corriendo (ver README.md)"
echo "  3. Prueba los webhooks usando las herramientas de Stripe/Twilio"
echo ""
print_info "Para ver logs en tiempo real:"
echo "  sudo tail -f /var/log/nginx/cosmicmind_access.log"
echo ""
