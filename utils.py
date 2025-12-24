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

# Funciones obsoletas removidas: check_if_run_is_active, wait_for_active_run_to_complete
# Ya no son necesarias con Responses API

def split_message(message, max_length=1600):
    """Función para dividir un texto largo en partes que cumplan con el límite de caracteres de Twilio."""
    return [message[i:i + max_length] for i in range(0, len(message), max_length)]

# Funciones obsoletas removidas: get_run_status, restart_run
# Ya no son necesarias con Responses API

async def send_to_assistant(
    client,
    content,
    conversation_id=None,
    thread_id=None,  # Mantener para compatibilidad
    assistant_openai_id=None,  # Ya no se usa con Responses API
    public_media_url=None,
    message_sid=None,
    media_type=None,
    logger=None,
    twilio_sid=None,
    twilio_auth_token=None,
    from_number=None,
    to_number=None
):
    """Enviar mensaje usando Responses API con conversation_id, procesando imágenes, audios y funciones."""
    try:
        # Usar conversation_id o thread_id para compatibilidad
        conv_id = conversation_id or thread_id

        # Construir el mensaje del usuario
        user_message_content = []

        # Verificar contenido de texto
        if content.strip():
            logger.info("Agregando contenido de texto al mensaje.")
            user_message_content.append({"type": "text", "text": content.strip()})

        # Procesar contenido de imagen
        if public_media_url and media_type and media_type.startswith("image/"):
            logger.info(f"Procesando imagen. URL: {public_media_url}")
            user_message_content.append({"type": "image_url", "image_url": {"url": public_media_url}})

        # Procesar contenido de audio
        elif public_media_url and media_type and media_type.startswith("audio/"):
            logger.info(f"Procesando audio desde el archivo local: {public_media_url}")
            transcribed_text = await transcribe_audio(public_media_url, logger)
            if transcribed_text:
                logger.info(f"Texto transcrito del audio: {transcribed_text}")
                user_message_content.append({"type": "text", "text": f"Mensaje de audio: {transcribed_text}"})
            else:
                return "Error al transcribir el audio."

        # Validación de contenido
        if not user_message_content:
            logger.error("No se recibió contenido válido para enviar.")
            return "Error: El mensaje no contiene texto ni multimedia."

        logger.info(f"Contenido que se enviará: {json.dumps(user_message_content, indent=2)}")

        # ===== RECUPERAR HISTORIAL DE MENSAJES PARA MANTENER CONTEXTO =====
        messages = []
        is_first_message = True

        if conv_id:
            try:
                from database import get_session, Message, Conversation
                from sqlalchemy import select

                async with get_session() as session:
                    # Obtener la conversación
                    conv_result = await session.execute(
                        select(Conversation).filter_by(conversation_id=conv_id)
                    )
                    conversation = conv_result.scalars().first()

                    if conversation:
                        # Recuperar mensajes previos de esta conversación (últimos 10 para no exceder tokens)
                        messages_result = await session.execute(
                            select(Message)
                            .filter_by(conversation_id=conversation.id)
                            .order_by(Message.created_at.desc())
                            .limit(10)
                        )
                        previous_messages = list(reversed(messages_result.scalars().all()))

                        # Si hay mensajes previos, no es el primer mensaje
                        if previous_messages:
                            is_first_message = False

                        # Construir historial de mensajes
                        for idx, msg in enumerate(previous_messages):
                            # Determinar el rol basado en el patrón del message_id:
                            # - UUIDs (36 chars con guiones) = mensajes del asistente
                            # - IDs de Twilio (empiezan con SM o MM) = mensajes del usuario
                            # - Como fallback: alternar (índices pares = user, impares = assistant)

                            message_id = msg.message_id

                            # Detectar UUID: formato xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx (36 caracteres)
                            is_uuid = (
                                len(message_id) == 36 and
                                message_id.count('-') == 4 and
                                all(c in '0123456789abcdefABCDEF-' for c in message_id)
                            )

                            # Detectar IDs de Twilio
                            is_twilio = message_id.startswith(('SM', 'MM', 'WA'))

                            if is_uuid:
                                role = "assistant"
                            elif is_twilio:
                                role = "user"
                            else:
                                # Fallback: alternar user/assistant
                                role = "user" if idx % 2 == 0 else "assistant"

                            messages.append({
                                "role": role,
                                "content": msg.message_content
                            })

                        logger.info(f"Recuperados {len(previous_messages)} mensajes previos para contexto")
                    else:
                        logger.warning(f"No se encontró conversación con ID: {conv_id}")

            except Exception as e:
                logger.error(f"Error al recuperar historial de mensajes: {e}")
                # Continuar sin historial en caso de error

        # ===== AGREGAR SYSTEM PROMPT PARA VENTAS EN EL PRIMER MENSAJE =====
        from sales_tools_definitions import SALES_SYSTEM_PROMPT, SALES_TOOLS

        if is_first_message:
            # Insertar el system prompt al inicio
            messages.insert(0, {
                "role": "system",
                "content": SALES_SYSTEM_PROMPT
            })
            logger.info("System prompt de ventas agregado (primer mensaje de la conversación)")

        # Agregar el mensaje actual del usuario
        messages.append({"role": "user", "content": user_message_content})

        # Realizar llamada a Responses API con conversation_id y function calling
        completion_params = {
            "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            "messages": messages,
            "tools": SALES_TOOLS,  # Agregar herramientas para function calling
            "tool_choice": "auto",  # El modelo decide cuándo llamar funciones
            "store": True  # Guardar en conversation history
        }

        # Agregar conversation_id en metadata para tracking
        if conv_id:
            completion_params["metadata"] = {"conversation_id": conv_id}

        logger.info(f"Llamando a Responses API con conversation_id: {conv_id} y {len(messages)} mensajes en el historial")

        # Llamar a la API de forma asíncrona
        response = await asyncio.to_thread(
            client.chat.completions.create,
            **completion_params
        )

        # ===== MANEJAR FUNCTION CALLING =====
        if response and response.choices and len(response.choices) > 0:
            response_message = response.choices[0].message

            # Verificar si el asistente quiere llamar funciones
            if response_message.tool_calls:
                logger.info(f"El asistente quiere llamar {len(response_message.tool_calls)} función(es)")

                # Agregar el mensaje del asistente (con tool_calls) al historial
                messages.append(response_message)

                # Variable para guardar sample_post si se genera
                sample_post_data = None

                # Ejecutar cada función solicitada
                for tool_call in response_message.tool_calls:
                    function_name = tool_call.function.name
                    function_args = json.loads(tool_call.function.arguments)

                    logger.info(f"Ejecutando función: {function_name} con argumentos: {function_args}")

                    # Ejecutar la función desde el function_map
                    if function_name in function_map:
                        try:
                            function_to_call = function_map[function_name]

                            # INYECTAR WHATSAPP AUTOMÁTICAMENTE para save_client_info_to_sheets
                            if function_name == "save_client_info_to_sheets" and from_number:
                                function_args["whatsapp"] = from_number
                                logger.info(f"WhatsApp inyectado automáticamente: {from_number}")

                            # Llamar la función con los argumentos
                            function_response = function_to_call(**function_args)

                            # Si la función es async, hacer await
                            if inspect.iscoroutinefunction(function_to_call):
                                function_response = await function_response

                            logger.info(f"Resultado de {function_name}: {json.dumps(function_response, ensure_ascii=False)[:300]}")

                            # Si hay sample_post en la respuesta, guardarlo Y eliminarlo del historial
                            if isinstance(function_response, dict) and "sample_post" in function_response:
                                sample_post_data = function_response.get("sample_post")
                                logger.info("Post de muestra detectado en la respuesta")

                                # Crear versión simplificada sin sample_post para el historial
                                simplified_response = {
                                    "success": function_response.get("success"),
                                    "message": function_response.get("message"),
                                    "sample_generated": True  # Solo indicamos que se generó
                                }
                            else:
                                simplified_response = function_response

                            # Agregar el resultado SIMPLIFICADO de la función al historial
                            messages.append({
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": function_name,
                                "content": json.dumps(simplified_response, ensure_ascii=False)
                            })
                        except Exception as func_error:
                            logger.error(f"Error ejecutando función {function_name}: {func_error}")
                            messages.append({
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": function_name,
                                "content": json.dumps({"success": False, "error": str(func_error)})
                            })
                    else:
                        logger.error(f"Función no encontrada: {function_name}")
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "name": function_name,
                            "content": json.dumps({"success": False, "error": "Función no disponible"})
                        })

                # Llamar nuevamente a la API con los resultados de las funciones
                completion_params["messages"] = messages
                second_response = await asyncio.to_thread(
                    client.chat.completions.create,
                    **completion_params
                )

                # Obtener la respuesta final del asistente
                if second_response and second_response.choices and len(second_response.choices) > 0:
                    final_message = second_response.choices[0].message.content
                    logger.info(f"Respuesta final después de ejecutar funciones: {final_message}")

                    # Construir respuesta base
                    response_parts = []

                    # Manejar caso donde content es None o vacío
                    if final_message:
                        response_parts.append({"text": {"value": final_message}})
                    else:
                        logger.warning("La respuesta después de funciones está vacía, usando mensaje por defecto")
                        response_parts.append({"text": {"value": "Perfecto, he guardado tu información. Un representante se pondrá en contacto contigo pronto."}})

                    # Si hay sample_post con imagen, agregarlo a la respuesta
                    if sample_post_data and sample_post_data.get("success"):
                        image_b64 = sample_post_data.get("image_base64")
                        instagram_caption = sample_post_data.get("instagram_caption", "")
                        instagram_hashtags = sample_post_data.get("instagram_hashtags", "")

                        if image_b64:
                            logger.info("Agregando imagen del post de muestra a la respuesta")
                            # Agregar la imagen como parte de la respuesta
                            response_parts.append({
                                "image": {
                                    "base64": image_b64,
                                    "caption": f"{instagram_caption}\n\n{instagram_hashtags}"
                                }
                            })
                            # Agregar texto explicativo
                            response_parts.append({
                                "text": {"value": "👆 Este es un ejemplo del tipo de contenido que creamos para ti."}
                            })
                        else:
                            logger.warning("sample_post generado pero sin imagen")

                    return response_parts

                else:
                    logger.error("No se recibió respuesta después de ejecutar funciones")
                    return [{"text": {"value": "He guardado tu información. Te contactaremos pronto."}}]

            # Si no hay tool_calls, es una respuesta normal
            elif response_message.content:
                assistant_message = response_message.content
                logger.info(f"Respuesta recibida: {assistant_message}")
                return [{"text": {"value": assistant_message}}]
            else:
                logger.error("No se recibió contenido ni tool_calls")
                return "Error: respuesta vacía del asistente."
        else:
            logger.error("No se recibió respuesta válida de la API.")
            return "Error al procesar la respuesta."

    except Exception as e:
        logger.error(f"Error al enviar el mensaje con conversation_id {conv_id}: {str(e)}")
        return f"Error al enviar el mensaje: {str(e)}"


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