# Ejecutar CosmicMind sin Systemd

Tu sistema no usa systemd (probablemente estás en Docker o WSL). He creado scripts alternativos para ejecutar la aplicación.

## Scripts Disponibles

### 1. `./start.sh` - Iniciar en Primer Plano

Inicia la aplicación en modo interactivo (verás los logs en pantalla).

```bash
./start.sh
```

**Uso:** Ideal para desarrollo y debugging. Presiona Ctrl+C para detener.

---

### 2. `./start-daemon.sh` - Iniciar como Daemon

Inicia la aplicación en segundo plano.

```bash
./start-daemon.sh
```

**Características:**
- Corre en segundo plano
- Guarda logs en `logs/cosmicmind.log`
- Guarda PID en `cosmicmind.pid`
- Se reinicia si ya estaba corriendo

---

### 3. `./stop-daemon.sh` - Detener Daemon

Detiene la aplicación que está corriendo en segundo plano.

```bash
./stop-daemon.sh
```

---

### 4. `./status.sh` - Ver Estado

Muestra el estado actual de la aplicación.

```bash
./status.sh
```

Muestra:
- ✅ Si está corriendo o no
- PID del proceso
- Uso de CPU y memoria
- Estado del puerto 5000
- Estado de Nginx

---

## Flujo de Trabajo Típico

### Para Desarrollo

```bash
# 1. Iniciar en primer plano (verás los logs)
./start.sh

# La app está corriendo...
# Presiona Ctrl+C cuando quieras detener
```

### Para Producción

```bash
# 1. Iniciar como daemon
./start-daemon.sh

# 2. Ver que está corriendo
./status.sh

# 3. Ver logs en tiempo real
tail -f logs/cosmicmind.log

# 4. Cuando necesites detener
./stop-daemon.sh
```

---

## Configurar Auto-inicio (Sin Systemd)

Si quieres que la app se inicie automáticamente, tienes varias opciones:

### Opción A: Supervisor (Recomendado)

```bash
# 1. Instalar supervisor
sudo apt install supervisor

# 2. Crear configuración
sudo nano /etc/supervisor/conf.d/cosmicmind.conf
```

Contenido:

```ini
[program:cosmicmind]
command=/home/user/CosmicMind-externo/venv/bin/hypercorn main:app --bind 127.0.0.1:5000 --workers 4
directory=/home/user/CosmicMind-externo
user=TU_USUARIO
autostart=true
autorestart=true
redirect_stderr=true
stdout_logfile=/home/user/CosmicMind-externo/logs/cosmicmind.log
environment=PATH="/home/user/CosmicMind-externo/venv/bin:%(ENV_PATH)s"
```

```bash
# 3. Recargar supervisor
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start cosmicmind

# 4. Comandos útiles
sudo supervisorctl status cosmicmind
sudo supervisorctl restart cosmicmind
sudo supervisorctl stop cosmicmind
```

### Opción B: Crontab @reboot

```bash
# 1. Editar crontab
crontab -e

# 2. Añadir esta línea
@reboot cd /home/user/CosmicMind-externo && ./start-daemon.sh

# 3. Guardar y salir
```

### Opción C: RC.local (si existe)

```bash
# 1. Editar rc.local
sudo nano /etc/rc.local

# 2. Añadir antes de 'exit 0'
su - TU_USUARIO -c "cd /home/user/CosmicMind-externo && ./start-daemon.sh"

# 3. Hacerlo ejecutable
sudo chmod +x /etc/rc.local
```

---

## Configuración de Nginx

La configuración de nginx que creamos sigue siendo la misma:

### Instalar Nginx

```bash
sudo apt update
sudo apt install nginx

# Copiar configuración
sudo cp nginx/agathoscreative.com.conf /etc/nginx/sites-available/agathoscreative.com

# Activar sitio
sudo ln -s /etc/nginx/sites-available/agathoscreative.com /etc/nginx/sites-enabled/

# Verificar
sudo nginx -t

# Reiniciar nginx
sudo service nginx restart
# o
sudo /etc/init.d/nginx restart
```

---

## Verificación Completa

### 1. Verificar que la app está corriendo

```bash
# Método 1: Con nuestro script
./status.sh

# Método 2: Verificar proceso
ps aux | grep hypercorn

# Método 3: Verificar puerto
lsof -i :5000
# o
netstat -tlnp | grep 5000
```

### 2. Probar la aplicación directamente

```bash
# Health check (si tienes ese endpoint)
curl http://localhost:5000/health

# O cualquier endpoint
curl http://localhost:5000/
```

### 3. Probar a través de Nginx

```bash
# Si configuraste Nginx
curl https://agathoscreative.com/health
curl https://agathoscreative.com/
```

---

## Logs

### Ver logs de la aplicación

```bash
# En tiempo real
tail -f logs/cosmicmind.log

# Últimas 100 líneas
tail -n 100 logs/cosmicmind.log

# Filtrar errores
grep -i error logs/cosmicmind.log
```

### Ver logs de Nginx

```bash
# Access log
sudo tail -f /var/log/nginx/cosmicmind_access.log

# Error log
sudo tail -f /var/log/nginx/cosmicmind_error.log
```

---

## Troubleshooting

### Error: "Port 5000 already in use"

```bash
# Ver qué está usando el puerto
lsof -i :5000

# Matar el proceso
kill -9 $(lsof -ti :5000)

# O usar nuestro script
./stop-daemon.sh
```

### Error: "Virtual environment not found"

```bash
# Crear virtual environment
python3 -m venv venv

# Instalar dependencias
venv/bin/pip install -r requirements.txt
```

### Error: ".env file not found"

```bash
# Crear archivo .env con tus variables
nano .env
```

Contenido mínimo:

```bash
# Base de datos
DB_NAME=tu_base_datos
DB_USER=tu_usuario
DB_PASSWORD=tu_contraseña
DB_HOST=localhost
DB_PORT=5432

# OpenAI
OPENAI_API_KEY=sk-xxxxx
ASSISTANT_ID=asst_xxxxx

# Stripe
STRIPE_SECRET_KEY=sk_live_xxxxx
STRIPE_WEBHOOK_SECRET=whsec_xxxxx

# Twilio
TWILIO_ACCOUNT_SID=ACxxxxx
TWILIO_AUTH_TOKEN=xxxxx
TWILIO_WHATSAPP_NUMBER=whatsapp:+14155238886

# Otros
TELEFONOS_A_NOTIFICAR=+1234567890
```

### La aplicación se detiene sola

Si usas `./start-daemon.sh` y la app se detiene:

1. Revisa los logs: `cat logs/cosmicmind.log`
2. Busca errores: `grep -i error logs/cosmicmind.log`
3. Verifica las variables de entorno en `.env`
4. Verifica la conexión a PostgreSQL

### Nginx devuelve 502 Bad Gateway

```bash
# 1. Verificar que la app esté corriendo
./status.sh

# 2. Si no está, iniciarla
./start-daemon.sh

# 3. Verificar logs de nginx
sudo tail -f /var/log/nginx/cosmicmind_error.log
```

---

## Comandos de Referencia Rápida

```bash
# Iniciar app (primer plano)
./start.sh

# Iniciar app (daemon)
./start-daemon.sh

# Detener daemon
./stop-daemon.sh

# Ver estado
./status.sh

# Ver logs
tail -f logs/cosmicmind.log

# Reiniciar nginx
sudo service nginx restart

# Ver procesos
ps aux | grep hypercorn

# Ver puertos
lsof -i :5000
netstat -tlnp | grep 5000
```

---

## Estructura de Archivos

```
CosmicMind-externo/
├── main.py                # Aplicación principal
├── requirements.txt       # Dependencias
├── .env                  # Variables de entorno (crear)
├── venv/                 # Virtual environment
├── logs/                 # Logs (se crea automáticamente)
│   └── cosmicmind.log
├── cosmicmind.pid        # PID del daemon (cuando corre)
├── start.sh              # Script de inicio (primer plano)
├── start-daemon.sh       # Script de inicio (daemon)
├── stop-daemon.sh        # Script para detener
├── status.sh             # Script de estado
└── nginx/                # Configuración de nginx
    ├── agathoscreative.com.conf
    └── *.md
```

---

## Integración con CI/CD

Si usas Docker o un sistema de deployment, puedes usar estos scripts en tus workflows:

```yaml
# Ejemplo GitHub Actions
- name: Start application
  run: ./start-daemon.sh

- name: Wait for app to start
  run: sleep 5

- name: Run tests
  run: ./run-tests.sh

- name: Stop application
  run: ./stop-daemon.sh
```

---

Si tienes problemas, revisa:
1. Los logs: `tail -f logs/cosmicmind.log`
2. El estado: `./status.sh`
3. Las variables de entorno en `.env`
4. La conexión a PostgreSQL
5. Los logs de nginx: `/var/log/nginx/cosmicmind_error.log`
