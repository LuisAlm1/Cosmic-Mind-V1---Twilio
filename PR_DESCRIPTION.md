# Configure Nginx for Webhooks (Stripe & Twilio)

## 🎯 Objetivo

Configurar Nginx como reverse proxy para los webhooks de Stripe y Twilio en el dominio `agathoscreative.com`.

## 📝 Cambios Realizados

### 1. Configuración de Nginx

- ✅ **nginx/cosmicmind.conf**: Configuración genérica de nginx con reverse proxy
- ✅ **nginx/agathoscreative.com.conf**: Configuración específica para el dominio agathoscreative.com
  - Reverse proxy al backend Quart (puerto 5000)
  - Configuración SSL/TLS con Let's Encrypt
  - Rate limiting (10 req/s general, 30 req/s webhooks)
  - Headers de seguridad (HSTS, X-Frame-Options, etc.)
  - Rutas específicas para webhooks de Stripe y Twilio
  - Mantiene sitio web estático existente

### 2. Configuración de Servicio

- ✅ **nginx/cosmicmind.service**: Archivo de servicio systemd
- ✅ **start.sh**: Script para iniciar en primer plano (con logs visibles)
- ✅ **start-daemon.sh**: Script para iniciar como daemon en segundo plano
- ✅ **stop-daemon.sh**: Script para detener daemon
- ✅ **status.sh**: Script para verificar estado de la aplicación

### 3. Documentación

- ✅ **nginx/README.md**: Guía completa de instalación y configuración
- ✅ **nginx/INSTALACION_agathoscreative.md**: Guía específica para agathoscreative.com
- ✅ **nginx/SIN_SYSTEMD.md**: Guía para sistemas sin systemd (Docker, WSL)

### 4. Correcciones de Código

- ✅ **database.py**: Corregidos errores de relaciones SQLAlchemy
  - Eliminado alias duplicado `threads` en modelo User
  - Comentada relación inválida en modelo Assistant

## 🔗 URLs de Webhooks Configuradas

Una vez aplicada esta configuración:

- **Stripe**: `https://agathoscreative.com/stripe-webhook`
- **Twilio**: `https://agathoscreative.com/twilio-externo`
- **Web App**: `https://agathoscreative.com/webapp-message`
- **Admin**: `https://agathoscreative.com/admin/conversations`

## 🚀 Cómo Usar

### Instalación Rápida

```bash
# 1. Backup de configuración actual
sudo cp /etc/nginx/sites-available/agathoscreative.com /etc/nginx/sites-available/agathoscreative.com.backup

# 2. Instalar nueva configuración
sudo cp nginx/agathoscreative.com.conf /etc/nginx/sites-available/agathoscreative.com

# 3. Verificar configuración
sudo nginx -t

# 4. Recargar Nginx
sudo systemctl reload nginx  # o: sudo service nginx reload

# 5. Iniciar aplicación
./start-daemon.sh

# 6. Verificar estado
./status.sh
```

### Documentación Completa

Ver `nginx/INSTALACION_agathoscreative.md` para:
- Instrucciones paso a paso
- Configuración de certificados SSL
- Configuración de variables de entorno (.env)
- Troubleshooting
- Alternativas sin systemd

## 🔒 Características de Seguridad

- ✅ SSL/TLS con certificados Let's Encrypt
- ✅ Rate limiting por IP
- ✅ Headers de seguridad (HSTS, X-Frame-Options, X-Content-Type-Options)
- ✅ Request buffering deshabilitado para webhooks (verificación de firmas)
- ✅ Logs separados para auditoría

## 📊 Arquitectura

```
Usuario/Webhook → Nginx (puerto 443) → Backend Quart (puerto 5000)
                                      ↓
                        O archivos estáticos (sitio web)
```

## ✅ Checklist de Testing

- [x] Virtual environment creado e instalado
- [x] Scripts de inicio funcionando
- [x] Aplicación corriendo en puerto 5000
- [x] Errores de SQLAlchemy corregidos
- [ ] Nginx configurado y recargado
- [ ] Webhooks probados en Stripe Dashboard
- [ ] Webhooks probados en Twilio Console
- [ ] Certificado SSL verificado

## 📝 Notas

- La configuración preserva el sitio web estático existente en `/var/www/agathoscreative.com/html`
- Los webhooks se configuran en rutas específicas que no interfieren con el sitio principal
- Se incluyen scripts para sistemas sin systemd (Docker, WSL, etc.)
- Todos los cambios son retrocompatibles

## 🐛 Bugs Corregidos

- ✅ `SAWarning: ORM mapped property User.conversations being assigned to attribute 'threads'`
- ✅ `InvalidRequestError: expression 'Thread' failed to locate a name`

---

**Commits incluidos:**
- Add nginx configuration for webhooks
- Add custom nginx configuration for agathoscreative.com
- Add scripts to run CosmicMind without systemd
- Fix SQLAlchemy relationship errors in database models
