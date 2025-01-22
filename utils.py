#utils.py
import os
import aiohttp
import requests
import shutil
import time
import asyncio
import logging
import json
import re
from openai import OpenAI
from tools import function_map  # Importar el diccionario de funciones
from twilio.rest import Client as TwilioClient
from pathlib import Path
import unicodedata
import inspect

ELEVEN_LABS_API_KEY = os.getenv("ELEVEN_LABS_API_KEY") 

# Configuración de la API de OpenAI
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Directorios y URLs públicas para almacenar imágenes y audios
PUBLIC_IMAGE_DIR = "/var/www/calaita/images/"
PUBLIC_IMAGE_URL = "https://calaita.mx/images/"
PUBLIC_AUDIO_DIR = "/var/www/calaita/audio/"
PUBLIC_AUDIO_URL = "https://calaita.mx/audio/"

# Asegurarse de que las carpetas públicas existan y manejar permisos
os.makedirs(PUBLIC_IMAGE_DIR, exist_ok=True)
os.makedirs(PUBLIC_AUDIO_DIR, exist_ok=True)

def sanitize_filename(filename):
    """
    Sanitiza el nombre del archivo eliminando caracteres no permitidos y
    evitando secuencias problemáticas como '..'.
    """
    # Normalizar unicode y eliminar acentos
    filename = unicodedata.normalize('NFKD', filename)
    filename = ''.join(c for c in filename if unicodedata.category(c) != 'Mn')
    filename = re.sub(r'\.+', '.', filename)
    filename = re.sub(r'[^\w\.-]', '_', filename)
    filename = filename.encode('ascii', 'ignore').decode('ascii')
    return filename

async def download_media_to_public(media_url, media_type, message_sid, logger, media_dir, public_url_base):
    if not media_url:
        logger.error("URL de media no válida.")
        return None

    try:
        auth = aiohttp.BasicAuth(os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN"))
        async with aiohttp.ClientSession(auth=auth) as session:
            async with session.get(media_url) as response:
                if response.status == 200:
                    media_extension = media_type.split('/')[-1]

                    # Validación de extensiones
                    valid_extensions = {
                        'image': ['jpeg', 'jpg', 'png', 'gif', 'webp'],
                        'audio': ['mpeg', 'mp3', 'wav', 'ogg', 'm4a', 'x-m4a']
                    }
                    if any(ext for ext in valid_extensions.get(media_type.split('/')[0], []) if ext == media_extension):
                        media_filename = sanitize_filename(f"{message_sid}.{media_extension}")
                        media_path = os.path.join(media_dir, media_filename)

                        # Descargar y guardar el archivo
                        with open(media_path, 'wb') as out_file:
                            out_file.write(await response.read())

                        # URL pública
                        public_url = f"{public_url_base.rstrip('/')}/{media_filename}"
                        logger.info(f"Archivo descargado y guardado en {public_url}")
                        return public_url
                    else:
                        logger.error(f"Extensión de archivo no soportada para {media_type}: {media_extension}")
                        return None
                else:
                    logger.error(f"Error al descargar media. Código de estado: {response.status}")
                    return None
    except Exception as e:
        logger.error(f"Error descargando media desde {media_url}: {str(e)}")
        return None

async def download_image_to_public(media_url, media_type, message_sid, logger):
    """Descargar imagen y guardarla en el directorio público."""
    return await download_media_to_public(media_url, media_type, message_sid, logger, PUBLIC_IMAGE_DIR, PUBLIC_IMAGE_URL)

async def download_audio_to_public(media_url, media_type, message_sid, logger):
    """Descargar archivo multimedia (audio) y guardarlo en el directorio público."""
    return await download_media_to_public(media_url, media_type, message_sid, logger, PUBLIC_AUDIO_DIR, PUBLIC_AUDIO_URL)

async def check_if_run_is_active(thread_id):
    """Verificar si hay un run activo en un thread dado."""
    try:
        runs = client.beta.threads.runs.list(thread_id=thread_id)
        return any(run.status == 'active' for run in runs.data)
    except Exception as e:
        logging.getLogger().error(f"Error al verificar run activo para el thread {thread_id}: {str(e)}")
        return False  # Puedes manejar la lógica para crear un nuevo thread si es necesario aquí

async def wait_for_active_run_to_complete(thread_id, timeout=180):
    """Esperar hasta que un run activo termine, con un timeout de 180 segundos."""
    start_time = time.time()
    while True:
        if not await check_if_run_is_active(thread_id):
            return
        if time.time() - start_time > timeout:
            raise TimeoutError(f"El run en el thread {thread_id} no se completó en {timeout} segundos.")
        await asyncio.sleep(1)

def split_message(message, max_length=1600):
    """Función para dividir un texto largo en partes que cumplan con el límite de caracteres de Twilio."""
    return [message[i:i + max_length] for i in range(0, len(message), max_length)]

async def get_run_status(thread_id, run_id):
    """Función que consulta el estado actual del run del asistente."""
    try:
        run_status = client.beta.threads.runs.retrieve(thread_id=thread_id, run_id=run_id)
        return run_status.status
    except Exception as e:
        logging.getLogger().error(f"Error al obtener el estado del run: {str(e)}")
        return None

async def restart_run(thread_id, run_id):
    """Función para reiniciar un run que ha fallado o excedido el tiempo de espera."""
    try:
        logging.getLogger().info(f"Reiniciando run {run_id} en el thread {thread_id}.")
        new_run = client.beta.threads.runs.create(thread_id=thread_id, assistant_id=assistant_openai_id)
        return new_run.id
    except Exception as e:
        logging.getLogger().error(f"Error al reiniciar el run: {str(e)}")
        return None

import asyncio
import json


async def send_to_assistant(
    client,
    content,
    thread_id,
    assistant_openai_id,
    public_media_url=None,
    message_sid=None,
    media_type=None,
    logger=None,
    twilio_sid=None,
    twilio_auth_token=None,
    from_number=None,
    to_number=None
):
    """Enviar mensaje al asistente y manejar la respuesta, incluyendo imágenes, audios y procesamiento de funciones."""
    try:
        # Iniciar el mensaje a enviar al asistente
        messages = [{"role": "user", "content": []}]

        # Verificar contenido de texto
        if content.strip():
            logger.info("Agregando contenido de texto al mensaje.")
            messages[0]["content"].append({"type": "text", "text": content.strip()})

        # Procesar contenido de imagen
        if public_media_url and media_type and media_type.startswith("image/"):
            logger.info(f"Procesando imagen. URL: {public_media_url}")
            #content="Resultado del analisis de la imagen:No esta disponible la recepcion de imagenes"
            messages[0]["content"].append({"type": "image_url", "image_url": {"url": public_media_url}})
            #messages[0]["content"].append({"type": "text", "text": content.strip()})

        # Procesar contenido de audio
        elif public_media_url and media_type and media_type.startswith("audio/"):
            logger.info(f"Procesando audio desde el archivo local: {public_media_url}")
            transcribed_text = await transcribe_audio(public_media_url, logger)
            if transcribed_text:
                logger.info(f"Texto transcrito del audio: {transcribed_text}")
                messages[0]["content"].append({"type": "text", "text": f"Mensaje de audio:{transcribed_text}"})
            else:
                return "Error al transcribir el audio."

        # Validación de contenido
        if not messages[0]["content"]:
            logger.error("No se recibió contenido válido para enviar al asistente.")
            return "Error: El mensaje no contiene texto ni multimedia."

        logger.info(f"Contenido que se enviará al asistente: {json.dumps(messages[0]['content'], indent=2)}")
        logger.info(json.dumps(messages, indent=2))


        # Control de concurrencia en el thread
        if await check_if_run_is_active(thread_id):
            logger.info(f"Esperando a que el run activo en el thread {thread_id} finalice antes de enviar otro mensaje.")
            await wait_for_active_run_to_complete(thread_id)

        # Intentar crear el mensaje del usuario y luego el run
        try:
            await asyncio.to_thread(client.beta.threads.messages.create, thread_id=thread_id, role="user", content=messages[0]["content"])
            logger.info(f"Iniciando run para el thread: {thread_id} Assistant: {assistant_openai_id}")
            run = await asyncio.to_thread(client.beta.threads.runs.create, thread_id=thread_id, assistant_id=assistant_openai_id)
        except Exception as e:
            error_message = str(e)
            # Si se detecta el error específico de que no se pueden agregar mensajes al thread porque hay un run activo
            if "active" in error_message:
                logger.error(f"Error al enviar el mensaje al asistente: {error_message}")
                logger.info("Esperando 3 segundos antes de reintentar.")
                await asyncio.sleep(3)
                # Llamar nuevamente a la función con los mismos parámetros para reintentar
                return await send_to_assistant(
                    client,
                    content,
                    thread_id,
                    assistant_openai_id,
                    public_media_url=public_media_url,
                    message_sid=message_sid,
                    media_type=media_type,
                    logger=logger,
                    twilio_sid=twilio_sid,
                    twilio_auth_token=twilio_auth_token,
                    from_number=from_number,
                    to_number=to_number
                )
            else:
                logger.exception("Ocurrió un error inesperado al intentar enviar el mensaje o iniciar el run.")
                return f"Lo siento, ocurrió un error inesperado: {error_message}"

        while True:
            # Monitoreo del estado del run
            run_status = await asyncio.to_thread(client.beta.threads.runs.retrieve, thread_id=thread_id, run_id=run.id)
            logger.info(f"Estado del run: {run_status.status}")

            if run_status.status == 'completed':
                # Obtener el último mensaje del asistente
                messages_list = await asyncio.to_thread(client.beta.threads.messages.list, thread_id=thread_id)
                last_message = next(
                    (msg.content for msg in reversed(messages_list.data) if msg.role == "assistant" and msg.run_id == run.id),
                    None
                )
                if last_message:
                    logger.info(f"Último mensaje del asistente: {last_message}")
                    return last_message
                else:
                    logger.error("No se encontró un mensaje del asistente.")
                    return "Error al procesar la respuesta del asistente."

            elif run_status.status == 'requires_action':
                # Manejo de la acción requerida por el asistente
                logger.info(f"El asistente requiere acción en el run {run.id}")
                required_action = run_status.required_action
                if required_action.type == 'submit_tool_outputs':
                    tool_calls = required_action.submit_tool_outputs.tool_calls
                    tool_outputs = []
                    for tool_call in tool_calls:
                        if tool_call.type == 'function':
                            result = await handle_function_execution(tool_call, logger, to_number)
                            tool_outputs.append({"tool_call_id": tool_call.id, "output": str(result)})
                    run = await asyncio.to_thread(
                        client.beta.threads.runs.submit_tool_outputs,
                        thread_id=thread_id,
                        run_id=run.id,
                        tool_outputs=tool_outputs
                    )
                else:
                    logger.error(f"Tipo de acción requerida no soportada: {required_action.type}")
                    return "El asistente requiere una acción que no está soportada."

            elif run_status.status == 'failed':
                logger.error(f"El run falló. Detalles: {run_status}")
                return "Lo siento, hubo un error al procesar tu solicitud."
            else:
                await asyncio.sleep(1)

    except TimeoutError as te:
        logger.error(f"TimeoutError: {str(te)}")
        return "La operación ha excedido el tiempo de espera. Por favor, intenta nuevamente."

    except Exception as e:
        logger.error(f"Error al enviar el mensaje al asistente en el thread {thread_id}: {str(e)}")
        return f"Error al enviar el mensaje al asistente: {str(e)}"


async def transcribe_audio(public_audio_url, logger):
    """Transcribir el audio utilizando la API de OpenAI."""
    try:
        response = requests.get(public_audio_url, stream=True)

        if response.status_code == 200:
            temp_audio_file = '/tmp/temp_audio.mp3'
            with open(temp_audio_file, 'wb') as audio_file:
                shutil.copyfileobj(response.raw, audio_file)

            with open(temp_audio_file, 'rb') as audio_data:
                transcribe_response = client.audio.transcriptions.create(
                    file=audio_data,
                    model="whisper-1",
                    response_format="text",
                    language="es"
                )

            logger.info(f"Transcripción del audio: {transcribe_response}")
            os.remove(temp_audio_file)  # Eliminar archivo temporal
            return transcribe_response
        else:
            logger.error(f"Error al descargar el archivo de audio: Status code {response.status_code}")
            return None

    except Exception as e:
        logger.error(f"Error al transcribir el audio: {str(e)}")
        return None


async def generate_audio_response(response_text, logger):
    #Generate an audio response using OPENAI.
    try:
        timestamp = int(time.time())
        speech_filename = f"response_audio_{timestamp}.mp3"
        speech_file_path = os.path.join(PUBLIC_AUDIO_DIR, speech_filename)

        def create_and_save_audio():
            response = client.audio.speech.create(
                model="tts-1",
                voice="nova",
                input=response_text
            )
            # Verificar si 'response' es un objeto de tipo bytes
            if isinstance(response, bytes):
                audio_content = response
            # Si 'response' es un objeto con 'content', como una respuesta HTTP
            elif hasattr(response, 'content'):
                audio_content = response.content
            else:
                logger.error("El objeto 'response' no contiene audio válido.")
                return

            with open(speech_file_path, 'wb') as audio_file:
                audio_file.write(audio_content)

        # Ejecutar el código bloqueante en un hilo separado
        await asyncio.to_thread(create_and_save_audio)

        public_audio_url = f"{PUBLIC_AUDIO_URL}{speech_filename}"
        logger.info(f"Audio de respuesta generado en: {public_audio_url}")
        return public_audio_url
    except Exception as e:
        logger.error(f"Error al generar respuesta en audio: {str(e)}")
        return None 

"""async def generate_audio_response(response_text, logger):
    #Generate an audio response using Eleven Labs Multilingual V2 model.
    try:
        timestamp = int(time.time())
        speech_filename = f"response_audio_{timestamp}.mp3"
        speech_file_path = os.path.join(PUBLIC_AUDIO_DIR, speech_filename)

        # Eleven Labs API endpoint and authentication
        voice_id = "gbTn1bmCvNgk0QEAVyfM"  # Your specified voice ID
        api_key = ELEVEN_LABS_API_KEY
        if not api_key:
            logger.error("Eleven Labs API key not found.")
            return None

        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

        headers = {
            "xi-api-key": api_key,
            "Content-Type": "application/json"
        }

        payload = {
            "text": response_text,
            "model_id": "eleven_multilingual_v2"  # Specify the Multilingual V2 model
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, json=payload) as resp:
                if resp.status == 200:
                    audio_content = await resp.read()
                    with open(speech_file_path, 'wb') as audio_file:
                        audio_file.write(audio_content)
                else:
                    error_message = await resp.text()
                    logger.error(f"Failed to generate audio: {resp.status}, {error_message}")
                    return None

        public_audio_url = f"{PUBLIC_AUDIO_URL}{speech_filename}"
        logger.info(f"Audio response generated at: {public_audio_url}")
        return public_audio_url
    except Exception as e:
        logger.error(f"Error generating audio response: {str(e)}")
        return None"""


import inspect

async def handle_function_execution(tool_call, logger, to_number):
    try:
        function_name = tool_call.function.name
        arguments_json = tool_call.function.arguments or "{}"  # Asegurar que no sea None
        
        logger.info(f"Recibidos argumentos JSON: {arguments_json}")
        parameters = json.loads(arguments_json)

        # Agregar 'to_number' solo a funciones específicas
        if function_name in ["make_bland_call", "send_multimedia", "imaginar_una_escena", "generate_video", "create_payment_link", "confirm_payment"]:
            logging.info(f"Enviando mensaje desde {os.getenv('TWILIO_PHONE_NUMBER')} a {to_number}")
            parameters['to_number'] = to_number  # Mantener el prefijo 'whatsapp:'

        logger.info(f"Ejecutando función '{function_name}' con los parámetros iniciales: {parameters}")

        # Verificar si la función existe en function_map
        func = function_map.get(function_name)
        if not func:
            error_message = f"La función '{function_name}' no está definida en function_map."
            logger.error(error_message)
            return error_message

        # Filtrar los parámetros válidos según la firma de la función
        signature = inspect.signature(func)
        valid_params = {
            key: value for key, value in parameters.items() if key in signature.parameters
        }

        logger.info(f"Parámetros filtrados para '{function_name}': {valid_params}")

        # Ejecutar la función (asincrónica o sincrónica)
        if asyncio.iscoroutinefunction(func):
            result = await func(**valid_params)
        else:
            result = func(**valid_params)

        logger.info(f"Resultado de la función '{function_name}': {result}")
        return result

    except json.JSONDecodeError as json_error:
        logger.error(f"Error de decodificación JSON en los parámetros: {str(json_error)}")
        return f"Error en el formato de los parámetros: {str(json_error)}"

    except Exception as e:
        logger.error(f"Error al ejecutar la función '{function_name}' con parámetros {parameters}: {str(e)}")
        return f"Error al ejecutar la función '{function_name}': {str(e)}"
        
"""async def analyze_image_with_gpt4o(public_media_url, logger):
    Analiza una imagen utilizando GPT-4O.
    try:
        logger.info(f"Analizando imagen con GPT-4O: {public_media_url}")
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "¿Qué ves en esta imagen?"},
                        {"type": "image_url", "image_url": {"url": public_media_url, "detail": "auto"}},
                    ],
                }
            ],
            max_tokens=300,
        )
        analysis_result = response.choices[0].message.content

        analysis_result="El sistema de reconocimiento de imagenes no esta disponible en este servicio."
        logger.info(f"Resultado del análisis de imagen: {analysis_result}")
        return analysis_result
    except Exception as e:
        logger.error(f"Error durante el análisis de la imagen con GPT-4O: {str(e)}")
        return "No se pudo analizar la imagen."




    
    Sanitiza el nombre del archivo eliminando caracteres no permitidos y
    evitando secuencias problemáticas como '..'.
    
    # Normalizar unicode y eliminar acentos
    nfkd_form = unicodedata.normalize('NFKD', filename)
    filename = "".join([c for c in nfkd_form if not unicodedata.combining(c)])
    # Reemplazar cualquier secuencia de puntos por un solo punto
    filename = re.sub(r'\.+', '.', filename)
    # Eliminar caracteres que no sean letras, números, guiones o puntos
    filename = re.sub(r'[^\w\.-]', '_', filename)
    # Convertir a ASCII y eliminar caracteres no ASCII
    filename = filename.encode('ascii', 'ignore').decode('ascii')
    return filename"""