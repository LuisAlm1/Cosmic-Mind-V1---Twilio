#main.py
from globals import current_user_phone
import os
import logging
import time
import asyncio
from uuid import uuid4
from dotenv import load_dotenv
from sqlalchemy.future import select
from quart import Quart, request as quart_request
from quart_cors import cors
from logging.handlers import RotatingFileHandler
from twilio.rest import Client
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy.ext.asyncio import AsyncSession
from twilio.twiml.messaging_response import MessagingResponse
from openai import OpenAI
from flask import Flask
from sqlalchemy.exc import IntegrityError
from routes import routes_bp
import json
from database import get_session, Payment, User, UserStatus, Conversation, create_tables
from sqlalchemy import select
# Importa el Blueprint o la ruta desde database.py
from database import admin_bp
from funciones import send_text_message
from client_config import get_client, ClientConfig


from funciones import(
    PUBLIC_MULTIMEDIA_DIR,
    PUBLIC_MULTIMEDIA_URL
)

from utils import (
    download_media_to_public,
    download_audio_to_public,
    send_to_assistant,
    generate_audio_response,
    split_message,
    PUBLIC_IMAGE_DIR,
    PUBLIC_IMAGE_URL
)
from database import get_session, User, Message, Image

# Inicializar la aplicación Quart con CORS
app = Quart(__name__)
app = cors(app)

# Registrar el blueprint de rutas
app.register_blueprint(routes_bp)
app.register_blueprint(admin_bp)  # Register the admin Blueprint


# Configuración del log
def setup_logging():
    log_handler = RotatingFileHandler('app.log', maxBytes=10**6, backupCount=3)
    log_handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s %(levelname)s: %(message)s')
    log_handler.setFormatter(formatter)
    app.logger.addHandler(log_handler)
    app.logger.setLevel(logging.INFO)

setup_logging()

# Cargar variables de entorno
load_dotenv()



# Validar que las variables de entorno críticas estén presentes
def validate_env_vars():
    required_vars = ['OPENAI_API_KEY', 'TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'TWILIO_PHONE_NUMBER', 'DB_NAME', 'DB_USER', 'DB_PASSWORD', 'DB_HOST', 'DB_PORT']
    for var in required_vars:
        if not os.getenv(var):
            raise EnvironmentError(f"Falta la variable de entorno: {var}")

validate_env_vars()

# Configuración de la API de OpenAI y Twilio
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
twilio_sid = os.getenv("TWILIO_ACCOUNT_SID")
twilio_token = os.getenv("TWILIO_AUTH_TOKEN")
twilio_client = Client(twilio_sid, twilio_token)

# Configuración del modelo de OpenAI a usar
DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

async def get_current_conversation_id(user_id):
    """Obtiene el ID de la conversación actual para un usuario, si existe."""
    async with get_session() as session:
        result = await session.execute(
            select(Conversation).filter_by(user_id=user_id).order_by(Conversation.created_at.desc())
        )
        conversation = result.scalars().first()
        return conversation.conversation_id if conversation else None

async def delete_conversation(conversation_id):
    """Marca una conversación como eliminada en la base de datos."""
    try:
        async with get_session() as session:
            result = await session.execute(
                select(Conversation).filter_by(conversation_id=conversation_id)
            )
            conversation = result.scalars().first()
            if conversation:
                conversation.is_deleted = True
                await session.commit()
                app.logger.info(f"Conversación marcada como eliminada: {conversation_id}")
    except Exception as e:
        app.logger.error(f"Error al eliminar la conversación {conversation_id}: {str(e)}")


@app.before_serving
async def startup():
    """Inicializa la aplicación y crea las tablas de la base de datos si no existen."""
    try:
        app.logger.info("Inicializando base de datos...")
        await create_tables()
        app.logger.info("Base de datos inicializada correctamente.")
    except Exception as e:
        app.logger.error(f"Error al inicializar la base de datos: {e}")
        raise

    app.logger.info("Aplicación iniciada. Usando Responses API con conversation_id.")

async def get_or_create_conversation(user_id, from_number, UserName=None):
    """Obtiene o crea una conversación para un usuario."""
    async with get_session() as session:
        result = await session.execute(
            select(Conversation).filter_by(user_id=user_id, is_deleted=False)
        )
        conversation = result.scalars().first()

        if conversation:
            app.logger.info(f"Conversación encontrada: {conversation.conversation_id}")
            return conversation

        try:
            # Crear nueva conversación con un ID único
            conversation_id = f"conv_{user_id}_{int(time.time())}"
            app.logger.info(f"Nueva conversación creada: {conversation_id}")

            new_conversation = Conversation(
                user_id=user_id,
                conversation_id=conversation_id,
                phone_number=str(from_number)
            )
            session.add(new_conversation)
            await session.commit()
            return new_conversation
        except Exception as e:
            app.logger.error(f"Error al crear una nueva conversación: {str(e)}")
            raise

async def get_conversation_for_number(from_number: str, session: AsyncSession):
    """Obtiene la conversación existente para un número de teléfono, si existe."""
    async with session.begin():
        result = await session.execute(
            select(Conversation).where(Conversation.phone_number == from_number).where(Conversation.is_deleted == False)
        )
        conversation = result.scalars().first()
        if conversation:
            return conversation
    return None

async def create_new_conversation_for_number(user_id, from_number, session, UserName):
    """Crea una nueva conversación y la guarda en la base de datos."""
    if user_id is None:
        app.logger.error(f"No se pudo obtener un user_id para el número: {from_number}")
        return None

    try:
        # Crear conversación
        conversation_id = f"conv_{user_id}_{int(time.time())}"

        conversation = Conversation(
            conversation_id=conversation_id,
            user_id=user_id,
            phone_number=str(from_number)
        )

        session.add(conversation)
        await session.commit()
        app.logger.info(f"Conversación creada: {conversation.conversation_id} para user_id: {user_id}")
        return conversation
    except Exception as e:
        app.logger.error(f"Error al crear una nueva conversación: {str(e)}")
        raise

async def save_message_to_db(from_number, message_body, message_sid, media_url=None, UserName=None):
    """Guardar un mensaje y su contenido multimedia en la base de datos."""
    user_id = await get_user_id(from_number)
    if not user_id:
        app.logger.error(f"No se pudo obtener un user_id para el número: {from_number}")
        return

    async with get_session() as session:
        conversation = await get_or_create_conversation(user_id, from_number, UserName)

        message = Message(
            conversation_id=conversation.id,
            message_id=message_sid,
            message_content=message_body
        )
        session.add(message)

        if media_url:
            media = Image(conversation_id=conversation.id, message_id=message_sid, image_url=media_url)
            session.add(media)

        await session.commit()
        app.logger.info(f"Mensaje guardado en la base de datos: {message_body}, URL: {media_url}")
        return conversation.id

async def get_user_id(from_number):
    # Asegúrate de que from_number sea una cadena
    from_number_str = str(from_number)  # Convierte el número a string

    async with get_session() as session:
        result = await session.execute(select(User).filter_by(phone_number=from_number_str))
        user = result.scalars().first()

        if user is None:
            # Aquí deberías crear un nuevo usuario
            user = User(phone_number=from_number_str)  # Usa el número convertido
            session.add(user)
            await session.commit()
            app.logger.info(f"Usuario creado para el número: {from_number_str}")

        return user.id if user else None

# Función obsoleta removida: get_or_create_thread
# Usar get_or_create_conversation en su lugar

# Función obsoleta removida: switch_assistant
# Ya no es necesaria con Responses API

@app.route('/twilio-externo', methods=['POST'])
async def twilio_webhook():
    """Webhook de Twilio para gestionar mensajes entrantes y responder."""
    form = await quart_request.form
    from_number = form.get('From')
    UserName = form.get('ProfileName')
    message_body = form.get('Body', '').strip()
    message_sid = form.get('MessageSid')

    # Manejar el comando `Reiniciar conversación`
    if message_body.lower() in ["reiniciar hilo", "reiniciar conversacion", "nueva conversacion"]:
        user_id = await get_user_id(from_number)
        current_conversation_id = await get_current_conversation_id(user_id)
        if current_conversation_id:
            # Marcar la conversación actual como eliminada
            await delete_conversation(current_conversation_id)
            response_message = "Conversación reiniciada exitosamente. Iniciando nueva conversación..."
        else:
            response_message = "No se encontró una conversación activa. Iniciando nueva conversación..."

        # Enviar la respuesta de confirmación
        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Procesar mensaje general (que no es un comando específico)
    asyncio.create_task(procesar_mensaje(form))
    return "", 200, {'Content-Type': 'text/plain'}


@app.route('/webhook/<client_id>', methods=['POST'])
async def client_webhook(client_id: str):
    """
    Webhook dinámico para clientes.
    Cada cliente tiene su propio endpoint: /webhook/agathos, /webhook/inmobiliaria-xyz, etc.
    """
    # Cargar configuración del cliente
    client_config = get_client(client_id)
    if not client_config:
        app.logger.error(f"Cliente no encontrado: {client_id}")
        return {"error": f"Cliente '{client_id}' no configurado"}, 404

    app.logger.info(f"Webhook recibido para cliente: {client_config.name}")

    form = await quart_request.form
    from_number = form.get('From')
    message_body = form.get('Body', '').strip()

    # Manejar el comando `Reiniciar conversación`
    if message_body.lower() in ["reiniciar hilo", "reiniciar conversacion", "nueva conversacion"]:
        user_id = await get_user_id(from_number)
        current_conversation_id = await get_current_conversation_id(user_id)
        if current_conversation_id:
            await delete_conversation(current_conversation_id)
            response_message = "Conversación reiniciada exitosamente. Iniciando nueva conversación..."
        else:
            response_message = "No se encontró una conversación activa. Iniciando nueva conversación..."

        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Procesar mensaje con la configuración del cliente
    asyncio.create_task(procesar_mensaje(form, client_config=client_config))
    return "", 200, {'Content-Type': 'text/plain'}


async def procesar_mensaje(form, client_config: ClientConfig = None):
    """Procesa un mensaje recibido, lo analiza y envía una respuesta."""
    from_number = form.get('From')
    UserName = form.get('ProfileName')
    message_body = form.get('Body', '').strip()
    message_sid = form.get('MessageSid')
    num_media = int(form.get('NumMedia', 0))

    # Determinar credenciales de Twilio a usar (del cliente o las por defecto)
    active_twilio_sid = client_config.twilio_sid if client_config else twilio_sid
    active_twilio_token = client_config.twilio_token if client_config else twilio_token
    active_twilio_number = client_config.twilio_number if client_config else os.getenv("TWILIO_PHONE_NUMBER")

    app.logger.info(f"Procesando mensaje de {from_number}: '{message_body}'")

    user_id = await get_user_id(from_number)
    if user_id is None:
        app.logger.error(f"No se pudo obtener un user_id para el número: {from_number}")
        return

    # Obtener o crear conversación
    conversation = await get_or_create_conversation(user_id, from_number, UserName)

    if conversation is None:
        app.logger.error(f"No se pudo crear o recuperar la conversación para user_id={user_id}.")
        return

    # Inicializa media_url y media_type
    media_url = None
    media_type = None
    public_media_url = None

    # Procesar contenido multimedia si existe
    if num_media > 0:
        media_url = form.get('MediaUrl0')
        media_type = form.get('MediaContentType0')
        if 'image' in media_type:
            app.logger.info(f"Descargando imagen de {media_url}")
            public_media_url = await download_media_to_public(
                media_url=media_url,
                media_type=media_type,
                message_sid=message_sid,
                logger=app.logger,
                media_dir=PUBLIC_MULTIMEDIA_DIR,
                public_url_base=PUBLIC_MULTIMEDIA_URL
            )
        elif 'audio' in media_type:
            app.logger.info(f"Descargando audio de {media_url}")
            public_media_url = await download_audio_to_public(
                media_url=media_url,
                media_type=media_type,
                message_sid=message_sid,
                logger=app.logger
            )
        else:
            app.logger.warning(f"Tipo de medio no soportado: {media_type}")

    if not message_body and not public_media_url:
        app.logger.error("El mensaje no contiene texto ni contenido multimedia.")
        await send_twilio_message(
            message_body="Error: El mensaje no contiene texto ni contenido multimedia válido.",
            to_number=from_number,
            twilio_credentials=(active_twilio_sid, active_twilio_token) if client_config else None,
            from_number=active_twilio_number if client_config else None
        )
        return

    if not message_body:
        message_body = "Contenido multimedia enviado."

    try:
        # Enviar el mensaje usando Responses API
        response = await send_to_assistant(
            client=client,
            content=message_body,
            conversation_id=conversation.conversation_id,
            public_media_url=public_media_url,
            message_sid=message_sid,
            media_type=media_type or '',
            logger=app.logger,
            twilio_sid=active_twilio_sid,
            twilio_auth_token=active_twilio_token,
            from_number=from_number,
            to_number=from_number,
            client_config=client_config
        )

        # Extraer texto e imágenes de la respuesta del asistente
        response_text = ''
        response_images = []

        if isinstance(response, list):
            for item in response:
                if isinstance(item, dict):
                    # Extraer texto
                    if 'text' in item:
                        if isinstance(item['text'], dict) and 'value' in item['text']:
                            response_text += item['text']['value']
                        else:
                            response_text += str(item['text'])
                    # Extraer imágenes
                    elif 'image' in item:
                        image_data = item['image']
                        response_images.append({
                            'base64': image_data.get('base64'),
                            'caption': image_data.get('caption', '')
                        })
                        app.logger.info("Imagen detectada en la respuesta")
                elif hasattr(item, 'text') and hasattr(item.text, 'value'):
                    response_text += item.text.value
                elif hasattr(item, 'value'):
                    response_text += item.value
                else:
                    response_text += str(item)
        elif hasattr(response, 'text') and hasattr(response.text, 'value'):
            response_text = response.text.value
        elif hasattr(response, 'value'):
            response_text = response.value
        else:
            response_text = str(response)

        app.logger.info(f"Respuesta generada por el asistente: {response_text}")

        # Credenciales para envío de mensajes
        twilio_creds = (active_twilio_sid, active_twilio_token) if client_config else None

        # Determinar si el usuario envió un mensaje de audio
        if media_type and media_type.startswith("audio/"):
            audio_response_url = await generate_audio_response(response_text, app.logger)
            if audio_response_url:
                app.logger.info(f"Respuesta en audio generada: {audio_response_url}")
                await send_twilio_message(
                    message_body="Aquí está tu respuesta en audio:",
                    to_number=from_number,
                    media_url=audio_response_url,
                    twilio_credentials=twilio_creds,
                    from_number=active_twilio_number if client_config else None
                )
            else:
                await send_twilio_message(
                    message_body=response_text,
                    to_number=from_number,
                    twilio_credentials=twilio_creds,
                    from_number=active_twilio_number if client_config else None
                )
        else:
            # Enviar mensaje de texto
            if response_text:
                await send_twilio_message(
                    message_body=response_text,
                    to_number=from_number,
                    twilio_credentials=twilio_creds,
                    from_number=active_twilio_number if client_config else None
                )

            # DESHABILITADO: Ya no enviamos imágenes automáticamente
            # El representante enviará el post de muestra manualmente
            # if response_images:
            #     ... código de envío de imágenes comentado ...
    except Exception as e:
        app.logger.error(f"Error en el procesamiento con el asistente: {e}")
        response_text = "Lo siento, hubo un error al procesar tu mensaje. Inténtalo más tarde."
        await send_twilio_message(
            message_body=response_text,
            to_number=from_number,
            twilio_credentials=(active_twilio_sid, active_twilio_token) if client_config else None,
            from_number=active_twilio_number if client_config else None
        )

    # Guardar mensajes en la base de datos
    try:
        existing_message = await check_existing_message(message_sid)
        if not existing_message:
            await save_message_to_db(
                from_number=from_number,
                message_body=message_body,
                message_sid=message_sid,
                media_url=public_media_url,
                UserName=UserName
            )
            app.logger.info(f"Mensaje guardado: {message_body}")

        # Guardar la respuesta del asistente
        if response_text:
            await save_message_to_db(
                from_number=from_number,
                message_body=response_text,
                message_sid=str(uuid4()),  # Genera un nuevo UUID para el mensaje del asistente
                UserName="Asistente"
            )
            app.logger.info("Mensaje del asistente guardado.")
    except IntegrityError as e:
        app.logger.error(f"Error de integridad al guardar mensaje: {e}")
        raise


async def check_existing_message(message_sid):
    """Verifica si un mensaje ya existe en la base de datos usando el message_id."""
    async with get_session() as session:
        result = await session.execute(select(Message).filter_by(message_id=message_sid))
        return result.scalar_one_or_none()

async def verify_media_url_accessible(media_url, logger, timeout=10):
    """
    Verifica que la URL de media sea accesible antes de enviarla a Twilio.
    Retorna (is_accessible, status_code, content_length, error_msg)
    """
    import aiohttp
    try:
        async with aiohttp.ClientSession() as session:
            async with session.head(media_url, timeout=aiohttp.ClientTimeout(total=timeout)) as response:
                content_length = response.headers.get('Content-Length', 'unknown')
                content_type = response.headers.get('Content-Type', 'unknown')
                logger.info(f"URL verification: {media_url} -> status={response.status}, content_length={content_length}, content_type={content_type}")
                if response.status == 200:
                    return (True, response.status, content_length, None)
                else:
                    return (False, response.status, content_length, f"HTTP {response.status}")
    except asyncio.TimeoutError:
        logger.error(f"URL verification timeout for: {media_url}")
        return (False, None, None, "Timeout")
    except Exception as e:
        logger.error(f"URL verification error for {media_url}: {str(e)}")
        return (False, None, None, str(e))


async def send_twilio_message(message_body, to_number, media_url=None, retry_count=0, max_retries=1,
                              twilio_credentials=None, from_number=None):
    """
    Enviar un mensaje (texto o multimedia) a través de la API de Twilio.

    Args:
        message_body: Texto del mensaje
        to_number: Número de destino
        media_url: URL de media opcional
        retry_count: Contador de reintentos
        max_retries: Máximo de reintentos
        twilio_credentials: Tupla opcional (sid, token) para usar credenciales de cliente
        from_number: Número de origen opcional (para multi-cliente)
    """
    try:
        # Usar credenciales del cliente o las por defecto
        if twilio_credentials:
            active_sid, active_token = twilio_credentials
        else:
            active_sid, active_token = twilio_sid, twilio_token

        active_from_number = from_number or os.getenv("TWILIO_PHONE_NUMBER")

        client = Client(active_sid, active_token)
        messages = split_message(message_body)

        app.logger.info(f"send_twilio_message - media_url recibida: {repr(media_url)}")
        app.logger.info(f"send_twilio_message - número de partes del mensaje: {len(messages)}")
        app.logger.info(f"send_twilio_message - enviando desde: {active_from_number}")

        # Verificar accesibilidad de la URL de media antes de enviar
        if media_url:
            is_accessible, status_code, content_length, error_msg = await verify_media_url_accessible(media_url, app.logger)
            if not is_accessible:
                app.logger.warning(f"Media URL no accesible: {media_url} - {error_msg}")
                if retry_count < max_retries:
                    app.logger.info(f"Reintentando en 2 segundos... (intento {retry_count + 1}/{max_retries})")
                    await asyncio.sleep(2)
                    return await send_twilio_message(message_body, to_number, media_url, retry_count + 1, max_retries,
                                                     twilio_credentials, from_number)
                else:
                    app.logger.error(f"Media URL sigue inaccesible después de {max_retries} reintentos. Enviando sin media.")
                    media_url = None  # Enviar sin imagen si no es accesible
            else:
                app.logger.info(f"Media URL verificada: accesible, {content_length} bytes")

        for i, part in enumerate(messages):
            if media_url:
                app.logger.info(f"Parte {i+1}: Enviando con media_url: {repr(media_url)}")
                client.messages.create(
                    body=part,
                    from_=active_from_number,
                    to=to_number,
                    media_url=[media_url]
                )
            else:
                client.messages.create(
                    body=part,
                    from_=active_from_number,
                    to=to_number
                )
    except Exception as e:
        app.logger.error(f"Error enviando mensaje Twilio: {str(e)}")


#---------------------------------------------- Webapp

@app.route('/webapp-message', methods=['POST'])
async def webapp_message():
    """
    Endpoint para recibir mensajes desde una web app y procesarlos.
    Similar al webhook de Twilio, pero adaptado para solicitudes desde tu aplicación web.
    """
    app.logger.info("Inicio de procesamiento en /webapp-message")
    try:
        # Obtener datos desde el cuerpo de la solicitud
        data = await quart_request.form
        if not data:
            app.logger.warning("Solicitud sin datos en el cuerpo.")
            return {"error": "El cuerpo de la solicitud no contiene datos válidos."}, 400

        from_user = data.get('from_user')
        message_body = data.get('message_body', '').strip()
        UserName = data.get('from_user')

        # Validar entrada
        if not from_user:
            app.logger.warning("Campo 'from_user' faltante o vacío.")
            return {"error": "El campo 'from_user' es obligatorio."}, 400
        if not message_body:
            app.logger.warning("Campo 'message_body' faltante o vacío.")
            return {"error": "El campo 'message_body' es obligatorio."}, 400

        # Obtener o crear el usuario
        user_id = await get_user_id(from_user)
        if not user_id:
            app.logger.warning(f"Usuario no encontrado o no pudo ser creado: {from_user}")
            return {"error": f"No se encontró un usuario asociado a '{from_user}'."}, 404

        # Obtener o crear conversación
        conversation = await get_or_create_conversation(user_id, from_user, UserName)
        if not conversation:
            app.logger.error(f"No se pudo crear u obtener una conversación para user_id={user_id}.")
            return {"error": "No se pudo crear u obtener una conversación para el usuario."}, 500

        # Enviar mensaje usando Responses API
        try:
            response = await send_to_assistant(
                client=client,
                content=message_body,
                conversation_id=conversation.conversation_id,
                logger=app.logger
            )
        except Exception as e:
            app.logger.error(f"Error al enviar el mensaje: {str(e)}")
            return {"error": "Error al comunicarse con la API."}, 500

        # Procesar la respuesta
        response_text = ""
        if isinstance(response, list):
            for item in response:
                if isinstance(item, dict) and 'text' in item:
                    if isinstance(item['text'], dict) and 'value' in item['text']:
                        response_text += item['text']['value']
                    else:
                        response_text += str(item['text'])
        elif isinstance(response, dict):
            response_text = response.get('text', '')
        else:
            response_text = str(response)

        app.logger.info(f"Respuesta generada: {response_text}")

        # Guardar mensaje en la base de datos
        try:
            await save_message_to_db(from_user, message_body, str(uuid4()))
        except Exception as e:
            app.logger.error(f"Error al guardar el mensaje en la base de datos: {str(e)}")
            return {"error": "Error al guardar el mensaje en la base de datos."}, 500

        # Responder al cliente
        return {
            "status": "success",
            "assistant_response": response_text
        }, 200

    except ValueError as ve:
        app.logger.error(f"Error de validación en /webapp-message: {str(ve)}")
        return {"error": "Solicitud inválida, verifique los datos enviados."}, 400
    except Exception as e:
        app.logger.exception("Excepción no manejada en /webapp-message")
        return {"error": "Ocurrió un error al procesar el mensaje."}, 500

def extract_text_from_response(response):
    """Extraer texto de la respuesta del asistente."""
    if isinstance(response, list):
        result = []
        for item in response:
            if isinstance(item, dict) and 'text' in item:
                if isinstance(item['text'], dict) and 'value' in item['text']:
                    result.append(item['text']['value'])
                else:
                    result.append(str(item['text']))
        return " ".join(result)
    elif isinstance(response, dict):
        return response.get('text', '')
    return str(response)


#---------------------------STRIPE

@app.route("/stripe-webhook", methods=["POST"])
async def stripe_webhook():
    """
    Webhook endpoint that handles Stripe's checkout.session.completed event
    to mark a Payment row as 'paid' in the database and notify admins via SMS.
    """
    # 1) Read raw request body (await necessary in Quart)
    payload = await quart_request.get_data()
    try:
        # 2) Parse JSON payload
        event = json.loads(payload) if payload else {}
    except Exception as e:
        app.logger.error(f"Webhook JSON parse error: {e}")
        return {"error": "Bad payload"}, 400

    # 3) Handle Stripe event
    if event.get("type") == "checkout.session.completed":
        session_data = event["data"]["object"]

        # Stripe Payment Link ID (e.g., "plink_1QeRNqR...")
        payment_link_id = session_data.get("payment_link")

        # Payment status from Stripe (should be "paid" if successful)
        stripe_payment_status = session_data.get("payment_status")  # e.g., "paid"

        app.logger.info(
            f"checkout.session.completed with Payment Link {payment_link_id}, status={stripe_payment_status}"
        )

        if payment_link_id and stripe_payment_status == "paid":
            async with get_session() as session:
                # Find the Payment row matching our stored Payment Link ID
                result = await session.execute(
                    select(Payment).where(Payment.payment_id == payment_link_id)
                )
                payment_row = result.scalars().first()

                if payment_row:
                    payment_row.status = "paid"
                    session.add(payment_row)

                    # Retrieve the associated user
                    user_result = await session.execute(
                        select(User).where(User.id == payment_row.user_id)
                    )
                    user = user_result.scalars().first()
                    if user:
                        if user.status != UserStatus.PAID_CUSTOMER:
                            user.status = UserStatus.PAID_CUSTOMER
                            session.add(user)

                        # Fetch the conversation_id for the user's phone number
                        conversation_result = await session.execute(
                            select(Conversation)
                            .where(Conversation.user_id == user.id)
                            .where(Conversation.is_deleted == False)
                            .order_by(Conversation.created_at.desc())  # Use the latest conversation
                        )
                        conversation = conversation_result.scalars().first()
                        conversation_id = conversation.conversation_id if conversation else None

                        await session.commit()
                        app.logger.info(f"Payment {payment_row.id} marked as PAID. Conversation ID: {conversation_id} User: {user}" )

                        # ----------------------------
                        # Send a message using Responses API
                        # ----------------------------
                        content=f'Corre la funcion confirm_payment con el parametro: {payment_link_id}'
                        if conversation_id:
                            try:
                                response=await send_to_assistant(
                                    client=client,
                                    content=content,
                                    conversation_id=conversation_id,
                                    logger=app.logger
                                )
                                response_text = ""
                                if isinstance(response, list):
                                    for item in response:
                                        if isinstance(item, dict) and 'text' in item:
                                            # Check if text is a dict with 'value' key (Responses API format)
                                            if isinstance(item['text'], dict) and 'value' in item['text']:
                                                response_text += item['text']['value']
                                            else:
                                                response_text += str(item['text'])
                                elif isinstance(response, dict):
                                    response_text = response.get('text', '')
                                else:
                                    response_text = str(response)

                                app.logger.info(f"Respuesta generada: {response_text}")
                                await send_twilio_message(
                                    message_body=response_text,
                                    to_number=user.phone_number
                                )
                                app.logger.info(
                                    f"Payment confirmation sent for conversation_id: {conversation_id}"
                                )
                            except Exception as assistant_error:
                                app.logger.error(
                                    f"Error sending payment confirmation: {assistant_error}"
                                )

                        # ----------------------------
                        # Send WhatsApp notifications here
                        # ----------------------------
                        phone_numbers_env = os.getenv("TELEFONOS_A_NOTIFICAR", "")
                        if phone_numbers_env:
                            phone_numbers_list = [
                                pn.strip() for pn in phone_numbers_env.split(",") if pn.strip()
                            ]

                            # Construct a descriptive message for each number
                            message_body = (
                                f"¡Pago confirmado!\n"
                                f"Payment ID: {payment_row.payment_id}\n"
                                f"Usuario: {user.name or user.phone_number}\n"
                                f"Monto: {payment_row.amount}\n"
                                f"Descripción: {payment_row.payment_description}\n"
                                f"Status: {payment_row.status}"
                            )
                            for number in phone_numbers_list:
                                try:
                                    send_result = send_text_message(message_body, number)
                                    app.logger.info(
                                        f"Notificación enviada a {number}: {send_result.get('message')}"
                                    )
                                except Exception as notify_err:
                                    app.logger.error(
                                        f"Error enviando notificación a {number}: {notify_err}"
                                    )
                    else:
                        app.logger.warning(f"User not found for payment link {payment_link_id}")
    else:
        app.logger.info(f"Unhandled event type: {event.get('type')}")

    # Always return 2xx so Stripe won't keep retrying
    return {"status": "ok"}, 200


@app.errorhandler(Exception)
async def handle_exception(e):
    app.logger.error(f"Excepción no manejada: {str(e)}")
    return "Internal Server Error", 500

@app.route('/', methods=['POST'])
async def inicio():
    """Webhook de Twilio para gestionar mensajes entrantes y responder."""
    form = await quart_request.form
    from_number = form.get('From')
    UserName = form.get('ProfileName')
    message_body = form.get('Body', '').strip()
    message_sid = form.get('MessageSid')

    # Manejar el comando `Reiniciar conversación`
    if message_body.lower() in ["reiniciar hilo", "reiniciar conversacion", "nueva conversacion"]:
        user_id = await get_user_id(from_number)
        current_conversation_id = await get_current_conversation_id(user_id)
        if current_conversation_id:
            # Marcar la conversación actual como eliminada
            await delete_conversation(current_conversation_id)
            response_message = "Conversación reiniciada exitosamente. Iniciando nueva conversación..."
        else:
            response_message = "No se encontró una conversación activa. Iniciando nueva conversación..."

        # Enviar la respuesta de confirmación
        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Procesar mensaje general (que no es un comando específico)
    asyncio.create_task(procesar_mensaje(form))
    return "", 200, {'Content-Type': 'text/plain'}

if __name__ == '__main__':
    app.run(host= '0.0.0.0', port=5000)
    #app.run(host='0.0.0.0', port=8009) #Puerto de produccion