#!/bin/bash
#
# Script para configurar PostgreSQL para CosmicMind
#

set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${GREEN}Configurando PostgreSQL para CosmicMind${NC}"
echo ""

# Variables
DB_NAME="cosmicmind"
DB_USER="cosmicmind_user"
DB_PASSWORD="Agathos2020"

# Crear usuario y base de datos
echo -e "${GREEN}[1/3]${NC} Creando usuario PostgreSQL..."
sudo -u postgres psql -c "CREATE USER $DB_USER WITH PASSWORD '$DB_PASSWORD';" 2>/dev/null || echo "Usuario ya existe"

echo -e "${GREEN}[2/3]${NC} Creando base de datos..."
sudo -u postgres psql -c "CREATE DATABASE $DB_NAME OWNER $DB_USER;" 2>/dev/null || echo "Base de datos ya existe"

echo -e "${GREEN}[3/3]${NC} Otorgando permisos..."
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE $DB_NAME TO $DB_USER;"

echo ""
echo -e "${GREEN}✅ PostgreSQL configurado correctamente${NC}"
echo ""
echo "Credenciales:"
echo "  Database: $DB_NAME"
echo "  User: $DB_USER"
echo "  Password: $DB_PASSWORD"
echo "  Host: localhost"
echo "  Port: 5432"
echo ""
