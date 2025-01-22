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
from database import get_session, Payment, User, UserStatus
from sqlalchemy import select
# Importa el Blueprint o la ruta desde database.py
from database import admin_bp
from funciones import send_text_message


from funciones import(
    PUBLIC_MULTIMEDIA_DIR,
    PUBLIC_MULTIMEDIA_URL
)

from utils import (
    download_media_to_public,
    download_audio_to_public,
    check_if_run_is_active,
    wait_for_active_run_to_complete,
    send_to_assistant,
    generate_audio_response,
    split_message,
    PUBLIC_IMAGE_DIR,
    PUBLIC_IMAGE_URL
    #analyze_image_with_gpt4o
)
from database import get_session, User, Thread, Message, Image, Assistant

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

# Almacenar en memoria información de usuarios y asistentes
default_assistant_from_env = os.getenv("DEFAULT_ASSISTANT_ID")
user_assistants = {}
available_assistants = {}
assistant_name_to_id = {}
DEFAULT_ASSISTANT_ID = None

async def get_current_thread_id(user_id, assistant_id):
    """Obtiene el ID del hilo actual para un usuario y asistente específicos, si existe."""
    async with get_session() as session:
        result = await session.execute(
            select(Thread).filter_by(user_id=user_id, assistant_id=assistant_id).order_by(Thread.created_at.desc())
        )
        thread = result.scalars().first()
        return thread.thread_id if thread else None

async def delete_openai_thread(thread_id):
    """Elimina un hilo específico en OpenAI si está disponible."""
    try:
        await asyncio.to_thread(client.beta.threads.delete, thread_id=thread_id)
        app.logger.info(f"Hilo eliminado: {thread_id}")
    except Exception as e:
        app.logger.error(f"Error al eliminar el hilo {thread_id} en OpenAI: {str(e)}")


async def fetch_available_assistants():
    """
    Sincroniza los asistentes disponibles desde OpenAI, los registra en la base de datos,
    y establece un asistente predeterminado según el archivo .env.
    """
    global available_assistants, assistant_name_to_id, DEFAULT_ASSISTANT_ID
    try:
        app.logger.info("Iniciando sincronización de asistentes desde OpenAI.")
        
        # Obtener la lista de asistentes desde OpenAI (sin await, porque es síncrono)
        assistants = client.beta.assistants.list()
        
        # Validar si se encontraron asistentes
        if not assistants or not hasattr(assistants, "data") or not assistants.data:
            app.logger.error("No se encontraron asistentes disponibles en OpenAI.")
            raise ValueError("La API de OpenAI no devolvió asistentes.")

        # Mapear los asistentes disponibles, manejando posibles valores None
        available_assistants = {
            assistant.id: (assistant.name.strip() if assistant.name else f"Unnamed Assistant {assistant.id}")
            for assistant in assistants.data
        }
        assistant_name_to_id = {
            name.lower(): id for id, name in available_assistants.items()
        }

        # Registrar asistentes en la base de datos
        async with get_session() as session:
            for assistant_id, assistant_name in available_assistants.items():
                existing_assistant = await session.execute(
                    select(Assistant).filter_by(assistant_id=assistant_id)
                )
                if not existing_assistant.scalars().first():
                    new_assistant = Assistant(assistant_id=assistant_id, assistant_name=assistant_name)
                    session.add(new_assistant)
            try:
                await session.commit()
            except Exception as db_error:
                app.logger.error(f"Error al registrar asistentes en la base de datos: {db_error}")
                raise

        # Configurar asistente predeterminado
        default_assistant_from_env = os.getenv("DEFAULT_ASSISTANT_ID")
        if default_assistant_from_env and default_assistant_from_env in available_assistants:
            DEFAULT_ASSISTANT_ID = default_assistant_from_env
            app.logger.info(
                f"Asistente por defecto configurado desde .env: {DEFAULT_ASSISTANT_ID} - "
                f"{available_assistants[DEFAULT_ASSISTANT_ID]}"
            )
        else:
            DEFAULT_ASSISTANT_ID = list(available_assistants.keys())[0]
            app.logger.warning(
                f"El asistente definido en .env ({default_assistant_from_env}) no está disponible en OpenAI. "
                f"Usando asistente alternativo: {DEFAULT_ASSISTANT_ID} - {available_assistants[DEFAULT_ASSISTANT_ID]}"
            )
    except Exception as e:
        app.logger.error(f"Error al sincronizar asistentes desde OpenAI: {str(e)}")
        raise


@app.before_serving
async def startup():
    await fetch_available_assistants()

async def get_or_create_openai_thread(user_id, assistant_id, UserName=None):
    async with get_session() as session:
        result = await session.execute(
            select(Thread).filter_by(user_id=user_id, assistant_id=assistant_id)
        )
        thread = result.scalars().first()

        if thread:
            app.logger.info(f"Thread encontrado: {thread.thread_id}")
            try:
                # Intenta verificar si el thread es válido
                await asyncio.to_thread(client.beta.threads.retrieve, thread_id=thread.thread_id)
                return thread.thread_id
            except Exception as e:
                app.logger.error(f"El thread_id '{thread.thread_id}' no existe en OpenAI: {str(e)}")
                await session.delete(thread)  # Eliminar thread inválido
                await session.commit()

        try:
            messages = [{"role": "user", "content": f"Comenzando una nueva conversación. Mi nombre es {UserName}"}]
            new_thread = await asyncio.to_thread(client.beta.threads.create, messages=messages)
            openai_thread_id = new_thread.id
            app.logger.info(f"Nuevo thread creado: {openai_thread_id} Con asistente: {assistant_id}")

            new_thread_entry = Thread(user_id=user_id, assistant_id=assistant_id, thread_id=openai_thread_id)
            session.add(new_thread_entry)
            await session.commit()
            return openai_thread_id
        except Exception as e:
            app.logger.error(f"Error al crear un nuevo thread en OpenAI: {str(e)}")
            raise

async def get_thread_id_for_number(from_number: str, session: AsyncSession):
    """Obtiene el thread existente para un número de teléfono, si existe."""
    async with session.begin():
        result = await session.execute(
            select(Thread).where(Thread.phone_number == from_number)
        )
        thread = result.scalars().first()  # Obtiene el primer resultado
        if thread:
            return thread  # Devuelve el thread si existe
    return None  # Devuelve None si no existe

async def create_new_thread_for_number(user_id, assistant_id, from_number, session, UserName):
    """Crea un nuevo hilo en OpenAI y lo guarda en la base de datos."""
    if user_id is None:
        app.logger.error(f"No se pudo obtener un user_id para el número: {from_number}")
        return None

    if assistant_id is None:
        app.logger.error("No se encontró un assistant_id para el usuario.")
        return None

    try:
        # Crear hilo en OpenAI
        messages = [{"role": "user", "content": f"Comenzando una nueva conversación. Mi nombre es {UserName}"}]
        new_thread = await asyncio.to_thread(client.beta.threads.create, messages=messages)
        openai_thread_id = new_thread.id

        # Guardar hilo en la base de datos
        thread = Thread(
            thread_id=openai_thread_id,
            user_id=user_id,
            assistant_id=assistant_id,
            phone_number=str(from_number)
        )

        session.add(thread)
        await session.commit()
        app.logger.info(f"Hilo creado: {thread.thread_id} para user_id: {user_id}")
        return thread
    except Exception as e:
        app.logger.error(f"Error al crear un nuevo thread en OpenAI: {str(e)}")
        raise

async def save_message_to_db(from_number, assistant_id, message_body, message_sid, media_url=None,UserName=None):
    """Guardar un mensaje y su contenido multimedia en la base de datos."""
    user_id = await get_user_id(from_number)
    if not user_id:
        app.logger.error(f"No se pudo obtener un user_id para el número: {from_number}")
        return  # O lanza una excepción si es necesario

    async with get_session() as session:
        thread = await get_or_create_thread(user_id, assistant_id, from_number, UserName)

        message = Message(
            thread_id=thread.id,
            message_id=message_sid,
            message_content=message_body
        )
        session.add(message)

        if media_url:
            media = Image(thread_id=thread.id, message_id=message_sid, image_url=media_url)
            session.add(media)

        await session.commit()
        app.logger.info(f"Mensaje guardado en la base de datos: {message_body}, URL: {media_url}")
        return thread.id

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

async def get_or_create_thread(user_id, assistant_id, from_number, UserName):
    """Obtiene un hilo existente o crea uno nuevo si no existe."""
    async with get_session() as session:
        result = await session.execute(
            select(Thread).filter_by(user_id=user_id, assistant_id=assistant_id).order_by(Thread.created_at.desc())
        )
        thread = result.scalars().first()

        if thread:
            try:
                # Verificar si el hilo existe en OpenAI
                await asyncio.to_thread(client.beta.threads.retrieve, thread_id=thread.thread_id)
                return thread  # Retorna el hilo válido
            except Exception as e:
                app.logger.error(f"Hilo inválido encontrado: {thread.thread_id}. Eliminando y recreando.")
                await session.delete(thread)  # Elimina el hilo inválido localmente
                await session.commit()

        # Crear un nuevo hilo si no existe o fue eliminado
        return await create_new_thread_for_number(user_id, assistant_id, from_number, session, UserName)

async def switch_assistant(user_phone, new_assistant_name,UserName=None):
    """Cambiar el asistente asociado a un usuario y crear un nuevo hilo si es necesario."""
    user_id = await get_user_id(user_phone)
    assistant_id = assistant_name_to_id.get(new_assistant_name.lower())
    if not assistant_id:
        raise ValueError("Asistente no encontrado")

    # Asegúrate de crear un nuevo hilo para el asistente cambiado
    thread_id = await get_or_create_openai_thread(user_id, assistant_id,UserName)
    return thread_id

# Diccionario para almacenar los usuarios en proceso de autenticación
pending_auth = {}

# Contraseña definida para acceder a la lista de asistentes
ACCESS_PASSWORD = "tu-contraseña-segura"

@app.route('/twilio-externo', methods=['POST'])
async def twilio_webhook():
    """Webhook de Twilio para gestionar mensajes entrantes y responder."""
    form = await quart_request.form
    from_number = form.get('From')
    UserName = form.get('ProfileName')
    message_body = form.get('Body', '').strip()
    message_sid = form.get('MessageSid')
    assistant_id = user_assistants.get(from_number, DEFAULT_ASSISTANT_ID)

    # Manejar el comando `List Assistants`
    if message_body.lower() == "list assistants":
        # Solicitar la contraseña antes de listar los asistentes
        pending_auth[from_number] = True
        response_message = "Por favor, ingresa la contraseña para ver los asistentes disponibles."
        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Verificar la contraseña ingresada por el usuario
    if from_number in pending_auth and pending_auth[from_number]:
        if message_body == ACCESS_PASSWORD:
            # Usuario autenticado, mostrar la lista de asistentes
            if available_assistants:
                assistants_list = "\n".join(
                    [f"{name} (ID: {assistant_id})" for assistant_id, name in available_assistants.items()]
                )
                response_message = f"Asistentes disponibles:\n{assistants_list}"
            else:
                response_message = "No se encontraron asistentes disponibles."
            # Finalizar el estado de autenticación
            pending_auth.pop(from_number, None)
        else:
            # Contraseña incorrecta
            response_message = "Contraseña incorrecta. Por favor, inténtalo nuevamente."

        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Manejar el comando `Cambiar a (nombre del asistente)`
    if message_body.lower().startswith("cambiar a "):
        assistant_name = message_body[10:].strip().lower()
        new_assistant_id = assistant_name_to_id.get(assistant_name)
        if new_assistant_id:
            user_assistants[from_number] = new_assistant_id
            assistant_id = new_assistant_id
            response_message = f"Asistente cambiado a '{available_assistants[new_assistant_id]}'."
            # Crear un nuevo hilo para el nuevo asistente
            user_id = await get_user_id(from_number)
            await get_or_create_openai_thread(user_id, assistant_id, UserName)
        else:
            response_message = "El nombre del asistente no es válido."
        
        # Enviar la respuesta de confirmación o de error
        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Manejar el comando `Reiniciar hilo`
    if message_body.lower() == "reiniciar hilo":
        user_id = await get_user_id(from_number)
        current_thread_id = await get_current_thread_id(user_id, assistant_id)  # Supongamos que existe esta función
        if current_thread_id:
            # Eliminar el hilo actual
            await delete_openai_thread(current_thread_id)  # Supongamos que esta función elimina el hilo

            # Crear un nuevo hilo
            new_thread_id = await get_or_create_openai_thread(user_id, assistant_id, UserName)
            response_message = "Hilo reiniciado exitosamente."
        else:
            response_message = "No se encontró un hilo activo para reiniciar."

        # Enviar la respuesta de confirmación o de error
        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Procesar mensaje general (que no es un comando específico)
    asyncio.create_task(procesar_mensaje(form, assistant_id))
    return "", 200, {'Content-Type': 'text/plain'}


async def procesar_mensaje(form, assistant_id):
    """Procesa un mensaje recibido, lo analiza y envía una respuesta."""
    from_number = form.get('From')
    UserName = form.get('ProfileName')
    message_body = form.get('Body', '').strip()
    message_sid = form.get('MessageSid')
    num_media = int(form.get('NumMedia', 0))

    app.logger.info(f"Procesando mensaje de {from_number}: '{message_body}'")

    user_id = await get_user_id(from_number)
    if user_id is None:
        app.logger.error(f"No se pudo obtener un user_id para el número: {from_number}")
        return

    assistant_id = user_assistants.get(from_number, DEFAULT_ASSISTANT_ID)
    if assistant_id is None:
        app.logger.error("No se encontró un assistant_id para el usuario.")
        return

    # Obtener o crear hilo
    thread = await get_or_create_thread(user_id, assistant_id, from_number, UserName)

    if thread is None:
        app.logger.error(f"No se pudo crear o recuperar el hilo para user_id={user_id}, assistant_id={assistant_id}.")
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
            to_number=from_number
        )
        return

    if not message_body:
        message_body = "Contenido multimedia enviado."

    try:
        # Enviar el mensaje al asistente
        response = await send_to_assistant(
            client=client,
            content=message_body,
            thread_id=thread.thread_id,
            assistant_openai_id=assistant_id,
            public_media_url=public_media_url,
            message_sid=message_sid,
            media_type=media_type or '',
            logger=app.logger,
            twilio_sid=twilio_sid,
            twilio_auth_token=twilio_token,
            from_number=from_number,
            to_number=from_number
        )

        # Extraer texto de la respuesta del asistente
        response_text = ''
        if isinstance(response, list):
            for item in response:
                if isinstance(item, dict) and 'text' in item:
                    response_text += item['text']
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

        # Determinar si el usuario envió un mensaje de audio
        if media_type and media_type.startswith("audio/"):
            audio_response_url = await generate_audio_response(response_text, app.logger)
            if audio_response_url:
                app.logger.info(f"Respuesta en audio generada: {audio_response_url}")
                await send_twilio_message(
                    message_body="Aquí está tu respuesta en audio:",
                    to_number=from_number,
                    media_url=audio_response_url
                )
            else:
                await send_twilio_message(
                    message_body=response_text,
                    to_number=from_number
                )
        else:
            await send_twilio_message(
                message_body=response_text,
                to_number=from_number
            )
    except Exception as e:
        app.logger.error(f"Error en el procesamiento con el asistente: {e}")
        response_text = "Lo siento, hubo un error al procesar tu mensaje. Inténtalo más tarde."
        await send_twilio_message(
            message_body=response_text,
            to_number=from_number
        )

    # Guardar mensajes en la base de datos
    try:
        existing_message = await check_existing_message(message_sid)
        if not existing_message:
            await save_message_to_db(
                from_number=from_number,
                assistant_id=assistant_id,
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
                assistant_id=assistant_id,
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

async def send_twilio_message(message_body, to_number, media_url=None):
    """Enviar un mensaje (texto o multimedia) a través de la API de Twilio."""
    try:
        client = Client(twilio_sid, twilio_token)
        messages = split_message(message_body)
        for part in messages:
            if media_url:
                client.messages.create(
                    body=part,
                    from_=os.getenv("TWILIO_PHONE_NUMBER"),
                    to=to_number,
                    media_url=[media_url]
                )
            else:
                client.messages.create(
                    body=part,
                    from_=os.getenv("TWILIO_PHONE_NUMBER"),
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
        assistant_name = data.get('assistant_name', '').strip().lower()
        UserName = data.get('from_user')

        # Validar entrada
        if not from_user:
            app.logger.warning("Campo 'from_user' faltante o vacío.")
            return {"error": "El campo 'from_user' es obligatorio."}, 400
        if not message_body:
            app.logger.warning("Campo 'message_body' faltante o vacío.")
            return {"error": "El campo 'message_body' es obligatorio."}, 400

        # Validar asistente
        assistant_id = assistant_name_to_id.get(assistant_name, DEFAULT_ASSISTANT_ID)
        if not assistant_id:
            app.logger.warning(f"Asistente no encontrado: {assistant_name}")
            return {"error": f"Asistente '{assistant_name}' no encontrado."}, 404

        # Obtener o crear el usuario
        user_id = await get_user_id(from_user)
        if not user_id:
            app.logger.warning(f"Usuario no encontrado o no pudo ser creado: {from_user}")
            return {"error": f"No se encontró un usuario asociado a '{from_user}'."}, 404

        # Obtener o crear hilo
        thread = await get_or_create_thread(user_id, assistant_id, from_user, UserName)
        if not thread:
            app.logger.error(f"No se pudo crear u obtener un hilo para user_id={user_id}, assistant_id={assistant_id}.")
            return {"error": "No se pudo crear u obtener un hilo para el usuario."}, 500

        # Enviar mensaje al asistente
        try:
            response = await send_to_assistant(
                client=client,
                content=message_body,
                thread_id=thread.thread_id,
                assistant_openai_id=assistant_id,
                logger=app.logger
            )
        except Exception as e:
            app.logger.error(f"Error al enviar el mensaje al asistente: {str(e)}")
            return {"error": "Error al comunicarse con el asistente."}, 500

        # Procesar la respuesta del asistente
        response_text = ""
        if isinstance(response, list):
            response_text = " ".join(str(item.text.value) for item in response if hasattr(item, 'text'))
        elif isinstance(response, dict):
            response_text = response.get('text', '')
        else:
            response_text = str(response)

        app.logger.info(f"Respuesta del asistente: {response_text}")


        # Guardar mensaje en la base de datos
        try:
            await save_message_to_db(from_user, assistant_id, message_body, str(uuid4()))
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
        return " ".join([item.get('text', '') for item in response if isinstance(item, dict)])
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

                        # Fetch the `thread_id` for the user's phone number and default assistant
                        thread_result = await session.execute(
                            select(Thread)
                            .where(Thread.user_id == user.id)
                            .where(Thread.assistant_id == DEFAULT_ASSISTANT_ID)
                            .order_by(Thread.created_at.desc())  # Use the latest thread
                        )
                        thread = thread_result.scalars().first()
                        thread_id = thread.thread_id if thread else None

                        await session.commit()
                        app.logger.info(f"Payment {payment_row.id} marked as PAID. Thread ID: {thread_id} User: {user}" )

                        # ----------------------------
                        # Send a message to the assistant
                        # ----------------------------
                        content='Corre la funcion payment_confirmation con los parametros: payment_confirmation:Pago confirmado'
                        if thread_id:
                            try:
                                response=await send_to_assistant(
                                    client=client,
                                    content=content,
                                    thread_id=thread_id,
                                    assistant_openai_id=DEFAULT_ASSISTANT_ID,
                                    logger=app.logger
                                )
                                response_text = ""
                                if isinstance(response, list):
                                    response_text = " ".join(str(item.text.value) for item in response if hasattr(item, 'text'))
                                elif isinstance(response, dict):
                                    response_text = response.get('text', '')
                                else:
                                    response_text = str(response)

                                app.logger.info(f"Respuesta del asistente: {response_text}")
                                await send_twilio_message(
                                    message_body=response_text,
                                    to_number=user.phone_number
                                )
                                app.logger.info(
                                    f"Payment confirmation sent to assistant for thread_id: {thread_id}"
                                )
                            except Exception as assistant_error:
                                app.logger.error(
                                    f"Error sending payment confirmation to assistant: {assistant_error}"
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
    assistant_id = user_assistants.get(from_number, DEFAULT_ASSISTANT_ID)

    # Manejar el comando `List Assistants`
    if message_body.lower() == "list assistants":
        # Solicitar la contraseña antes de listar los asistentes
        pending_auth[from_number] = True
        response_message = "Por favor, ingresa la contraseña para ver los asistentes disponibles."
        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Verificar la contraseña ingresada por el usuario
    if from_number in pending_auth and pending_auth[from_number]:
        if message_body == ACCESS_PASSWORD:
            # Usuario autenticado, mostrar la lista de asistentes
            if available_assistants:
                assistants_list = "\n".join(
                    [f"{name} (ID: {assistant_id})" for assistant_id, name in available_assistants.items()]
                )
                response_message = f"Asistentes disponibles:\n{assistants_list}"
            else:
                response_message = "No se encontraron asistentes disponibles."
            # Finalizar el estado de autenticación
            pending_auth.pop(from_number, None)
        else:
            # Contraseña incorrecta
            response_message = "Contraseña incorrecta. Por favor, inténtalo nuevamente."

        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Manejar el comando `Cambiar a (nombre del asistente)`
    if message_body.lower().startswith("cambiar a "):
        assistant_name = message_body[10:].strip().lower()
        new_assistant_id = assistant_name_to_id.get(assistant_name)
        if new_assistant_id:
            user_assistants[from_number] = new_assistant_id
            assistant_id = new_assistant_id
            response_message = f"Asistente cambiado a '{available_assistants[new_assistant_id]}'."
            # Crear un nuevo hilo para el nuevo asistente
            user_id = await get_user_id(from_number)
            await get_or_create_openai_thread(user_id, assistant_id, UserName)
        else:
            response_message = "El nombre del asistente no es válido."
        
        # Enviar la respuesta de confirmación o de error
        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Manejar el comando `Reiniciar hilo`
    if message_body.lower() == "reiniciar hilo":
        user_id = await get_user_id(from_number)
        current_thread_id = await get_current_thread_id(user_id, assistant_id)  # Supongamos que existe esta función
        if current_thread_id:
            # Eliminar el hilo actual
            await delete_openai_thread(current_thread_id)  # Supongamos que esta función elimina el hilo

            # Crear un nuevo hilo
            new_thread_id = await get_or_create_openai_thread(user_id, assistant_id, UserName)
            response_message = "Hilo reiniciado exitosamente."
        else:
            response_message = "No se encontró un hilo activo para reiniciar."

        # Enviar la respuesta de confirmación o de error
        response = MessagingResponse()
        response.message(response_message)
        return str(response)

    # Procesar mensaje general (que no es un comando específico)
    asyncio.create_task(procesar_mensaje(form, assistant_id))
    return "", 200, {'Content-Type': 'text/plain'}

if __name__ == '__main__':
    app.run(host= '0.0.0.0', port=5000)
    #app.run(host='0.0.0.0', port=8009) #Puerto de produccion