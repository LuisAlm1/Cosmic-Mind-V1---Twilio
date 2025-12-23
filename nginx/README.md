# Configuración de Nginx para CosmicMind

Esta configuración establece un reverse proxy de Nginx para la aplicación CosmicMind, con soporte optimizado para webhooks de Stripe y Twilio.

## Requisitos Previos

1. **Nginx instalado**
   ```bash
   sudo apt update
   sudo apt install nginx
   ```

2. **Certbot para SSL (Let's Encrypt)**
   ```bash
   sudo apt install certbot python3-certbot-nginx
   ```

3. **Aplicación corriendo en puerto 5000**
   - Verifica que tu aplicación Quart esté ejecutándose
   - Puedes usar systemd o un proceso manager como supervisor

## Instalación

### 1. Copiar la configuración

```bash
# Copiar el archivo de configuración
sudo cp nginx/cosmicmind.conf /etc/nginx/sites-available/cosmicmind

# Crear enlace simbólico
sudo ln -s /etc/nginx/sites-available/cosmicmind /etc/nginx/sites-enabled/
```

### 2. Personalizar la configuración

Edita `/etc/nginx/sites-available/cosmicmind` y reemplaza:

- `tu-dominio.com` con tu dominio real
- Las rutas de certificados SSL si son diferentes

```bash
sudo nano /etc/nginx/sites-available/cosmicmind
```

### 3. Obtener certificado SSL

```bash
# Obtener certificado SSL de Let's Encrypt
sudo certbot --nginx -d tu-dominio.com -d www.tu-dominio.com

# El certificado se renovará automáticamente
```

### 4. Verificar la configuración

```bash
# Verificar sintaxis
sudo nginx -t

# Si todo está bien, recargar Nginx
sudo systemctl reload nginx
```

## Configuración de la Aplicación como Servicio

### Crear servicio systemd

Crea `/etc/systemd/system/cosmicmind.service`:

```ini
[Unit]
Description=CosmicMind Quart Application
After=network.target postgresql.service

[Service]
Type=simple
User=tu-usuario
WorkingDirectory=/home/user/CosmicMind-externo
Environment="PATH=/home/user/CosmicMind-externo/venv/bin"

# Cargar variables de entorno
EnvironmentFile=/home/user/CosmicMind-externo/.env

# Ejecutar con Hypercorn (servidor ASGI)
ExecStart=/home/user/CosmicMind-externo/venv/bin/hypercorn main:app --bind 127.0.0.1:5000 --workers 4

Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### Activar el servicio

```bash
# Recargar systemd
sudo systemctl daemon-reload

# Iniciar el servicio
sudo systemctl start cosmicmind

# Habilitar para que inicie automáticamente
sudo systemctl enable cosmicmind

# Verificar estado
sudo systemctl status cosmicmind
```

## Configurar Webhooks

### Stripe

1. Ve a tu **Stripe Dashboard** → **Developers** → **Webhooks**
2. Agrega un nuevo endpoint:
   - URL: `https://tu-dominio.com/stripe-webhook`
   - Eventos a escuchar: `checkout.session.completed`
3. Copia el **Webhook Secret** y agrégalo a tu archivo `.env`:
   ```
   STRIPE_WEBHOOK_SECRET=whsec_xxxxxxxxxxxxx
   ```

### Twilio

1. Ve a tu **Twilio Console** → **WhatsApp** → **Senders**
2. Configura el webhook para mensajes entrantes:
   - URL: `https://tu-dominio.com/twilio-externo`
   - Método: POST
3. El webhook alternativo está en: `https://tu-dominio.com/`

## Características de Seguridad

La configuración incluye:

✅ **Rate Limiting**: Protección contra ataques de fuerza bruta
- General: 10 req/s
- Webhooks: 30 req/s

✅ **SSL/TLS**: Certificados Let's Encrypt con renovación automática

✅ **Headers de Seguridad**:
- HSTS (Strict Transport Security)
- X-Frame-Options
- X-Content-Type-Options
- X-XSS-Protection

✅ **Request Buffering Deshabilitado**: Para webhooks (necesario para verificación de firmas)

✅ **Logs Separados**: Para debugging y auditoría

## Verificación

### Probar configuración

```bash
# Ver logs de Nginx
sudo tail -f /var/log/nginx/cosmicmind_access.log
sudo tail -f /var/log/nginx/cosmicmind_error.log

# Ver logs de la aplicación
sudo journalctl -u cosmicmind -f

# Probar endpoint
curl https://tu-dominio.com/health
```

### Probar webhooks

**Stripe**: Usa el **Stripe CLI** para enviar eventos de prueba
```bash
stripe listen --forward-to https://tu-dominio.com/stripe-webhook
stripe trigger checkout.session.completed
```

**Twilio**: Usa el **Twilio Console** para enviar mensajes de prueba

## Mantenimiento

### Renovación de certificados SSL

Los certificados se renuevan automáticamente, pero puedes forzar la renovación:

```bash
sudo certbot renew --dry-run  # Prueba
sudo certbot renew            # Renovación real
```

### Actualizar configuración

```bash
# Editar configuración
sudo nano /etc/nginx/sites-available/cosmicmind

# Verificar
sudo nginx -t

# Recargar
sudo systemctl reload nginx
```

### Reiniciar servicios

```bash
# Reiniciar aplicación
sudo systemctl restart cosmicmind

# Reiniciar Nginx
sudo systemctl restart nginx
```

## Monitoreo

### Verificar estado de servicios

```bash
# Nginx
sudo systemctl status nginx

# Aplicación
sudo systemctl status cosmicmind

# Base de datos
sudo systemctl status postgresql
```

### Ver uso de recursos

```bash
# Ver procesos
ps aux | grep hypercorn

# Ver conexiones
sudo netstat -tlnp | grep 5000
sudo netstat -tlnp | grep 443
```

## Troubleshooting

### Nginx no inicia

```bash
# Verificar sintaxis
sudo nginx -t

# Ver logs de error
sudo tail -f /var/log/nginx/error.log
```

### Webhooks no funcionan

1. Verifica que la aplicación esté corriendo: `sudo systemctl status cosmicmind`
2. Verifica los logs: `sudo journalctl -u cosmicmind -f`
3. Verifica que Nginx esté pasando las requests: `sudo tail -f /var/log/nginx/cosmicmind_access.log`
4. Verifica las firmas de Stripe/Twilio en los logs

### 502 Bad Gateway

- La aplicación no está corriendo en el puerto 5000
- Verifica: `sudo systemctl status cosmicmind`
- Verifica: `sudo lsof -i :5000`

### Certificado SSL expirado

```bash
# Renovar manualmente
sudo certbot renew --force-renewal

# Recargar Nginx
sudo systemctl reload nginx
```

## Seguridad Adicional (Opcional)

### Proteger endpoints de admin con autenticación

```bash
# Crear archivo de contraseñas
sudo apt install apache2-utils
sudo htpasswd -c /etc/nginx/.htpasswd admin

# Descomentar líneas en la configuración de /admin/
```

### Firewall (UFW)

```bash
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable
```

### Fail2ban para protección contra bots

```bash
sudo apt install fail2ban
# Configurar jail para Nginx
```

## Variables de Entorno Requeridas

Asegúrate de tener estas variables en tu archivo `.env`:

```bash
# Base de datos
DB_NAME=tu_base_datos
DB_USER=tu_usuario
DB_PASSWORD=tu_contraseña
DB_HOST=localhost
DB_PORT=5432

# OpenAI
OPENAI_API_KEY=sk-xxxxxxxxxxxxx
ASSISTANT_ID=asst_xxxxxxxxxxxxx

# Stripe
STRIPE_SECRET_KEY=sk_live_xxxxxxxxxxxxx
STRIPE_WEBHOOK_SECRET=whsec_xxxxxxxxxxxxx

# Twilio
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxx
TWILIO_WHATSAPP_NUMBER=whatsapp:+14155238886

# Notificaciones
TELEFONOS_A_NOTIFICAR=+1234567890,+0987654321
```

## Contacto y Soporte

Para problemas específicos, revisa los logs y documenta el error antes de buscar ayuda.
