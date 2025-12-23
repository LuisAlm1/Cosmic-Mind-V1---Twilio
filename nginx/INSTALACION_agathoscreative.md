# Instalación para agathoscreative.com

Esta guía te ayudará a integrar la configuración de webhooks con tu dominio existente.

## Situación Actual

Actualmente tienes:
- ✅ Nginx instalado y funcionando
- ✅ Dominio: `agathoscreative.com` configurado
- ✅ Sitio web estático en `/var/www/agathoscreative.com/html`
- ✅ Certificado SSL (probablemente ya configurado)

## Objetivo

Añadir webhooks para tu aplicación CosmicMind manteniendo tu sitio web actual.

---

## Opción 1: Reemplazar Configuración (Recomendado)

Esta opción mantiene tu sitio estático y añade los webhooks.

### Paso 1: Backup de tu configuración actual

```bash
sudo cp /etc/nginx/sites-available/agathoscreative.com /etc/nginx/sites-available/agathoscreative.com.backup
```

### Paso 2: Reemplazar con la nueva configuración

```bash
sudo cp /home/user/CosmicMind-externo/nginx/agathoscreative.com.conf /etc/nginx/sites-available/agathoscreative.com
```

### Paso 3: Verificar la configuración

```bash
sudo nginx -t
```

Si todo está bien, verás:
```
nginx: configuration file /etc/nginx/nginx.conf test is successful
```

### Paso 4: Recargar Nginx

```bash
sudo systemctl reload nginx
```

### Paso 5: Verificar que funciona

```bash
# Verificar que tu sitio web sigue funcionando
curl -I https://agathoscreative.com

# Verificar que el backend responde (si la app está corriendo)
curl -I https://agathoscreative.com/health
```

---

## Opción 2: Solo Webhooks en Subdirectorio

Si prefieres mantener TODO tu sitio estático y solo añadir las rutas de webhooks, usa este enfoque:

### Archivo simplificado (solo webhooks)

Edita `/etc/nginx/sites-available/agathoscreative.com`:

```bash
sudo nano /etc/nginx/sites-available/agathoscreative.com
```

Y reemplaza TODO el contenido con:

```nginx
# Rate limiting
limit_req_zone $binary_remote_addr zone=general:10m rate=10r/s;
limit_req_zone $binary_remote_addr zone=webhooks:10m rate=30r/s;

# Backend
upstream cosmicmind_backend {
    server 127.0.0.1:5000;
    keepalive 64;
}

server {
    listen 80;
    listen [::]:80;
    server_name agathoscreative.com www.agathoscreative.com;

    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
    }

    location / {
        return 301 https://$server_name$request_uri;
    }
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name agathoscreative.com www.agathoscreative.com;

    # SSL (ajusta las rutas si son diferentes)
    ssl_certificate /etc/letsencrypt/live/agathoscreative.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/agathoscreative.com/privkey.pem;

    # Logs
    access_log /var/log/nginx/agathoscreative_access.log;
    error_log /var/log/nginx/agathoscreative_error.log;

    client_max_body_size 10M;

    # WEBHOOKS
    location /stripe-webhook {
        limit_req zone=webhooks burst=10 nodelay;
        proxy_pass http://cosmicmind_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_request_buffering off;
    }

    location /twilio-externo {
        limit_req zone=webhooks burst=20 nodelay;
        proxy_pass http://cosmicmind_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_request_buffering off;
    }

    location /webapp-message {
        limit_req zone=general burst=5 nodelay;
        proxy_pass http://cosmicmind_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /admin/ {
        limit_req zone=general burst=5 nodelay;
        proxy_pass http://cosmicmind_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /prueba/ {
        limit_req zone=general burst=5 nodelay;
        proxy_pass http://cosmicmind_backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Tu sitio web estático
    location / {
        root /var/www/agathoscreative.com/html;
        index index.html index.htm;
        try_files $uri $uri/ =404;
    }
}
```

---

## Configurar el Servicio Systemd

Para que tu aplicación Quart se inicie automáticamente:

```bash
# Ejecutar el script de configuración
cd /home/user/CosmicMind-externo
sudo ./nginx/setup-service.sh
```

O manualmente:

```bash
# 1. Copiar servicio
sudo cp nginx/cosmicmind.service /etc/systemd/system/

# 2. Editar y cambiar USER_PLACEHOLDER por tu usuario
sudo sed -i "s/USER_PLACEHOLDER/$USER/g" /etc/systemd/system/cosmicmind.service

# 3. Recargar systemd
sudo systemctl daemon-reload

# 4. Iniciar servicio
sudo systemctl start cosmicmind

# 5. Habilitar inicio automático
sudo systemctl enable cosmicmind

# 6. Verificar estado
sudo systemctl status cosmicmind
```

---

## Verificar que Todo Funciona

### 1. Verificar que el servicio está corriendo

```bash
sudo systemctl status cosmicmind
```

Deberías ver `Active: active (running)`

### 2. Verificar que escucha en el puerto 5000

```bash
sudo lsof -i :5000
```

Deberías ver el proceso de Python/Hypercorn

### 3. Verificar que Nginx está activo

```bash
sudo systemctl status nginx
```

### 4. Probar los endpoints

```bash
# Tu sitio web estático
curl https://agathoscreative.com

# Health check de la API
curl https://agathoscreative.com/health

# Ver logs en tiempo real
sudo tail -f /var/log/nginx/agathoscreative_access.log
```

---

## URLs de Webhooks para Configurar

Una vez que todo funcione, configura estos webhooks:

### Stripe
- URL: `https://agathoscreative.com/stripe-webhook`
- Eventos: `checkout.session.completed`

### Twilio
- URL: `https://agathoscreative.com/twilio-externo`
- Método: POST

---

## Troubleshooting

### Error: "502 Bad Gateway"

La aplicación no está corriendo en el puerto 5000:

```bash
# Verificar servicio
sudo systemctl status cosmicmind

# Ver logs
sudo journalctl -u cosmicmind -n 50

# Reiniciar servicio
sudo systemctl restart cosmicmind
```

### Error: "nginx: configuration test failed"

Hay un error de sintaxis en la configuración:

```bash
# Ver el error específico
sudo nginx -t

# Restaurar backup si es necesario
sudo cp /etc/nginx/sites-available/agathoscreative.com.backup /etc/nginx/sites-available/agathoscreative.com
sudo systemctl reload nginx
```

### Los webhooks no responden

1. Verifica que la app esté corriendo:
   ```bash
   curl http://localhost:5000/health
   ```

2. Verifica los logs de Nginx:
   ```bash
   sudo tail -f /var/log/nginx/agathoscreative_error.log
   ```

3. Verifica los logs de la aplicación:
   ```bash
   sudo journalctl -u cosmicmind -f
   ```

### Verificar certificados SSL

```bash
# Ver cuándo expiran
sudo certbot certificates

# Renovar si es necesario
sudo certbot renew
```

---

## Comandos Útiles

```bash
# Ver logs de Nginx en tiempo real
sudo tail -f /var/log/nginx/agathoscreative_access.log

# Ver logs de la aplicación
sudo journalctl -u cosmicmind -f

# Reiniciar Nginx
sudo systemctl restart nginx

# Reiniciar aplicación
sudo systemctl restart cosmicmind

# Ver estado de todo
sudo systemctl status nginx cosmicmind

# Verificar qué está escuchando en qué puerto
sudo netstat -tlnp | grep -E ':(80|443|5000)'
```

---

## Notas Importantes

1. **Tu sitio web estático seguirá funcionando** - La configuración mantiene `/var/www/agathoscreative.com/html`

2. **Los webhooks estarán en rutas específicas** - No afectarán tu sitio principal

3. **La aplicación debe estar corriendo** - Usa systemd para que se inicie automáticamente

4. **Variables de entorno** - Asegúrate de tener el archivo `.env` configurado en `/home/user/CosmicMind-externo/.env`

---

Si tienes problemas, revisa los logs primero:
- Nginx: `/var/log/nginx/agathoscreative_error.log`
- Aplicación: `sudo journalctl -u cosmicmind -n 100`
