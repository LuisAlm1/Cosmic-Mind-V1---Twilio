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
PUBLIC_IMAGE_DIR = "/var/www/agathoscreative/images/"
PUBLIC_IMAGE_URL = "https://agathoscreative.com/images/"
PUBLIC_AUDIO_DIR = "/var/www/agathoscreative/audio/"
PUBLIC_AUDIO_URL = "https://agathoscreative.com/audio/"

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

import inspect
from tools import function_map

async def send_to_assistant(
    client,
    content,
    conversation_id=None,
    thread_id=None,
    assistant_openai_id=None,
    public_media_url=None,
    message_sid=None,
    media_type=None,
    logger=None,
    twilio_sid=None,
    twilio_auth_token=None,
    from_number=None,
    to_number=None,
    client_config=None
):
    """Enviar mensaje usando /v1/responses API con conversation para mantener contexto."""
    try:
        conv_id = conversation_id or thread_id

        # ===== CONSTRUIR MENSAJE DEL USUARIO =====
        user_message_content = []

        if content.strip():
            logger.info("Agregando contenido de texto al mensaje.")
            user_message_content.append({"type": "input_text", "text": content.strip()})

        # Procesar imagen
        if public_media_url and media_type and media_type.startswith("image/"):
            logger.info(f"Procesando imagen. URL: {public_media_url}")
            # Formato correcto para Responses API: image_url es string directo
            user_message_content.append({"type": "input_image", "image_url": public_media_url})
            # Agregar notificación de texto para que el asistente sepa la URL de la imagen
            user_message_content.append({"type": "input_text", "text": f"[IMAGEN RECIBIDA: {public_media_url}]"})

        # Procesar audio
        elif public_media_url and media_type and media_type.startswith("audio/"):
            logger.info(f"Procesando audio desde: {public_media_url}")
            from utils import transcribe_audio
            transcribed_text = await transcribe_audio(public_media_url, logger)
            if transcribed_text:
                logger.info(f"Texto transcrito: {transcribed_text}")
                user_message_content.append({"type": "input_text", "text": f"Mensaje de audio: {transcribed_text}"})
            else:
                return "Error al transcribir el audio."

        if not user_message_content:
            logger.error("No se recibió contenido válido.")
            return "Error: El mensaje no contiene texto ni multimedia."

        logger.info(f"Contenido a enviar: {json.dumps(user_message_content, indent=2)}")

        # ===== VERIFICAR SI ES PRIMER MENSAJE Y OBTENER OPENAI CONVERSATION ID =====
        is_first_message = True
        openai_conversation_id = None

        if conv_id:
            try:
                from database import get_session, Message, Conversation
                from sqlalchemy import select, func

                async with get_session() as session:
                    conv_result = await session.execute(
                        select(Conversation).filter_by(conversation_id=conv_id)
                    )
                    conversation = conv_result.scalars().first()

                    if conversation:
                        count_result = await session.execute(
                            select(func.count(Message.id))
                            .filter_by(conversation_id=conversation.id)
                        )
                        message_count = count_result.scalar()
                        is_first_message = (message_count == 0)

                        # Obtener openai_conversation_id si ya existe (openai_metadata es JSON/dict o None)
                        if conversation.openai_metadata and isinstance(conversation.openai_metadata, dict):
                            openai_conversation_id = conversation.openai_metadata.get("openai_conversation_id")

                        logger.info(f"Mensajes en conversación: {message_count}, primer_mensaje: {is_first_message}, openai_conv_id: {openai_conversation_id}")

            except Exception as e:
                logger.error(f"Error verificando primer mensaje: {e}")

        # ===== CREAR CONVERSACIÓN EN OPENAI SI ES PRIMER MENSAJE =====
        if is_first_message and not openai_conversation_id:
            logger.info("Creando nueva conversación en OpenAI...")
            headers = {
                "Authorization": f"Bearer {os.getenv('OPENAI_API_KEY')}",
                "Content-Type": "application/json"
            }

            try:
                create_conv_response = await asyncio.to_thread(
                    requests.post,
                    "https://api.openai.com/v1/conversations",
                    headers=headers,
                    json={},
                    timeout=30
                )

                if create_conv_response.status_code == 200:
                    conv_data = create_conv_response.json()
                    openai_conversation_id = conv_data.get("id")
                    logger.info(f"Conversación creada en OpenAI: {openai_conversation_id}")

                    # Guardar el openai_conversation_id en nuestra base de datos
                    if conv_id:
                        async with get_session() as session:
                            conv_result = await session.execute(
                                select(Conversation).filter_by(conversation_id=conv_id)
                            )
                            conversation = conv_result.scalars().first()
                            if conversation:
                                # Crear un nuevo diccionario para evitar problemas con JSON mutable
                                openai_metadata = conversation.openai_metadata.copy() if conversation.openai_metadata else {}
                                openai_metadata["openai_conversation_id"] = openai_conversation_id
                                conversation.openai_metadata = openai_metadata
                                await session.commit()
                                logger.info(f"OpenAI conversation_id guardado en DB: {openai_conversation_id}")
                else:
                    error_data = create_conv_response.text
                    logger.error(f"Error creando conversación en OpenAI ({create_conv_response.status_code}): {error_data}")
                    return f"Error al crear conversación: {create_conv_response.status_code}"

            except Exception as e:
                logger.error(f"Excepción al crear conversación en OpenAI: {e}")
                return f"Error al crear conversación: {str(e)}"

        # ===== CONSTRUIR INPUT PARA /v1/responses =====
        from sales_tools_definitions import SALES_SYSTEM_PROMPT, SALES_TOOLS

        # Usar el system prompt del cliente si está configurado, o el por defecto
        if client_config and client_config.system_prompt:
            active_system_prompt = client_config.system_prompt
            logger.info(f"Usando system prompt del cliente: {client_config.name}")
        else:
            active_system_prompt = SALES_SYSTEM_PROMPT
            logger.info("Usando system prompt por defecto")

        # Usar las herramientas del cliente si están configuradas, o las por defecto
        if client_config and client_config.tools:
            active_tools = client_config.tools
            logger.info(f"Usando {len(active_tools)} herramientas del cliente: {client_config.name}")
        else:
            active_tools = SALES_TOOLS
            logger.info("Usando herramientas por defecto")

        input_messages = []

        if is_first_message:
            # System prompt solo en primer mensaje (formato Responses API)
            input_messages.append({
                "role": "system",
                "content": [{"type": "input_text", "text": active_system_prompt}]
            })
            logger.info("System prompt agregado (primer mensaje)")

        # Mensaje del usuario
        input_messages.append({
            "role": "user",
            "content": user_message_content
        })

        # Construir body para /v1/responses
        request_body = {
            "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            "conversation": openai_conversation_id,  # CLAVE: usar el ID de OpenAI
            "input": input_messages
        }

        # Agregar tools (del cliente o por defecto)
        if active_tools:
            request_body["tools"] = active_tools
            request_body["tool_choice"] = "auto"

        logger.info(f"POST /v1/responses con conversation: {openai_conversation_id}")

        # Headers
        headers = {
            "Authorization": f"Bearer {os.getenv('OPENAI_API_KEY')}",
            "Content-Type": "application/json"
        }

        # Llamar a /v1/responses
        response_raw = await asyncio.to_thread(
            requests.post,
            "https://api.openai.com/v1/responses",
            headers=headers,
            json=request_body,
            timeout=120
        )

        # Verificar errores HTTP
        if response_raw.status_code != 200:
            error_text = response_raw.text
            logger.error(f"Error API {response_raw.status_code}: {error_text}")
            return f"Error al comunicarse con OpenAI: {response_raw.status_code}"

        # Parsear respuesta
        response_json = response_raw.json()
        logger.info(f"Respuesta de /v1/responses (primeros 500 chars): {json.dumps(response_json, ensure_ascii=False)[:500]}")

        # Extraer output
        output = response_json.get("output", [])
        if not output:
            logger.error("No se recibió output en la respuesta")
            return "Error: respuesta vacía del asistente"

        first_output = output[0] if isinstance(output, list) else output
        logger.info(f"first_output type: {type(first_output)}, keys: {first_output.keys() if isinstance(first_output, dict) else 'N/A'}")
        logger.info(f"first_output completo: {json.dumps(first_output, ensure_ascii=False)[:1000]}")

        # Variable para sample_post
        sample_post_data = None

        # ===== MANEJAR FUNCTION CALLING =====
        # Responses API devuelve type="function_call" directamente
        if isinstance(first_output, dict) and first_output.get("type") == "function_call":
            logger.info("El asistente quiere llamar una función")

            # Extraer datos del function_call
            function_name = first_output.get("name")
            function_args_str = first_output.get("arguments", "{}")
            tool_call_id = first_output.get("call_id")  # Responses API usa "call_id"

            logger.info(f"Ejecutando: {function_name}")

            # Usar function_map del cliente si está disponible, o el global
            if client_config and client_config.function_map:
                active_function_map = client_config.function_map
                logger.info(f"Usando function_map del cliente: {client_config.name}")
            else:
                active_function_map = function_map
                logger.info("Usando function_map global")

            try:
                function_args = json.loads(function_args_str)

                if function_name in active_function_map:
                    function_to_call = active_function_map[function_name]

                    # Inyectar WhatsApp y sheets_id automáticamente si la función los acepta
                    func_params = inspect.signature(function_to_call).parameters

                    if 'whatsapp' in func_params and from_number:
                        function_args["whatsapp"] = from_number
                        logger.info(f"WhatsApp inyectado: {from_number}")

                    if 'sheets_id' in func_params and client_config and client_config.sheets_id:
                        function_args["sheets_id"] = client_config.sheets_id
                        logger.info(f"Sheets ID inyectado: {client_config.sheets_id}")

                    # Ejecutar
                    function_response = function_to_call(**function_args)

                    if inspect.iscoroutinefunction(function_to_call):
                        function_response = await function_response

                    logger.info(f"Resultado: {json.dumps(function_response, ensure_ascii=False)[:300]}")

                    # Guardar sample_post
                    if isinstance(function_response, dict) and "sample_post" in function_response:
                        sample_post_data = function_response.get("sample_post")
                        logger.info("Sample post detectado")

                        # Versión simplificada
                        simplified_response = {
                            "success": function_response.get("success"),
                            "message": function_response.get("message"),
                            "sample_generated": True
                        }
                    else:
                        simplified_response = function_response

                    # Preparar resultado para enviar de vuelta
                    tool_result = {
                        "type": "function_call_output",
                        "call_id": tool_call_id,
                        "output": json.dumps(simplified_response, ensure_ascii=False)
                    }
                else:
                    logger.error(f"Función no encontrada: {function_name}")
                    tool_result = {
                        "type": "function_call_output",
                        "call_id": tool_call_id,
                        "output": json.dumps({"success": False, "error": "Función no disponible"})
                    }

            except Exception as func_error:
                logger.error(f"Error ejecutando función: {func_error}")
                tool_result = {
                    "type": "function_call_output",
                    "call_id": tool_call_id,
                    "output": json.dumps({"success": False, "error": str(func_error)})
                }

            # Enviar resultado de vuelta
            second_request_body = {
                "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                "conversation": openai_conversation_id,
                "input": [tool_result]
            }

            logger.info("Enviando resultado de función")

            second_response_raw = await asyncio.to_thread(
                requests.post,
                "https://api.openai.com/v1/responses",
                headers=headers,
                json=second_request_body,
                timeout=120
            )

            if second_response_raw.status_code == 200:
                second_response_json = second_response_raw.json()
                second_output = second_response_json.get("output", [])

                if second_output:
                    second_message = second_output[0] if isinstance(second_output, list) else second_output

                    # Extraer texto de la segunda respuesta
                    response_parts = []
                    content_items = second_message.get("content", [])

                    for item in content_items:
                        if item.get("type") == "output_text":
                            response_parts.append({"text": {"value": item.get("text", "")}})

                    # Agregar imagen si hay sample_post
                    if sample_post_data:
                        image_b64 = sample_post_data.get("image_base64")
                        instagram_caption = sample_post_data.get("instagram_caption", "")
                        instagram_hashtags = sample_post_data.get("instagram_hashtags", "")

                        if image_b64:
                            logger.info("Agregando imagen a la respuesta")
                            response_parts.append({
                                "image": {
                                    "base64": image_b64,
                                    "caption": f"{instagram_caption}\n\n{instagram_hashtags}"
                                }
                            })
                            response_parts.append({
                                "text": {"value": "👆 Este es un ejemplo del tipo de contenido que creamos para ti."}
                            })

                    return response_parts
                else:
                    return [{"text": {"value": "He guardado tu información. Te contactaremos pronto."}}]
            else:
                logger.error(f"Error en segunda llamada: {second_response_raw.status_code}")
                logger.error(f"Detalle del error: {second_response_raw.text[:500] if second_response_raw.text else 'Sin detalle'}")
                return [{"text": {"value": "He guardado tu información. Te contactaremos pronto."}}]

        # Si es un mensaje normal (no function call)
        elif isinstance(first_output, dict) and first_output.get("type") == "message":
            tool_calls = first_output.get("tool_calls", [])

            if tool_calls:
                logger.info(f"El asistente quiere llamar {len(tool_calls)} función(es)")

                # Ejecutar funciones
                tool_results = []

                for tool_call in tool_calls:
                    # Soporte para ambos formatos: Responses API y Chat Completions API
                    if "function" in tool_call:
                        # Formato Chat Completions: {"function": {"name": "...", "arguments": "..."}}
                        function_name = tool_call.get("function", {}).get("name")
                        function_args_str = tool_call.get("function", {}).get("arguments", "{}")
                    else:
                        # Formato Responses API: {"name": "...", "arguments": "..."}
                        function_name = tool_call.get("name")
                        function_args_str = tool_call.get("arguments", "{}")

                    tool_call_id = tool_call.get("id")

                    logger.info(f"Ejecutando: {function_name}")

                    try:
                        function_args = json.loads(function_args_str)

                        if function_name in function_map:
                            function_to_call = function_map[function_name]

                            # Inyectar WhatsApp
                            if function_name == "save_client_info_to_sheets" and from_number:
                                function_args["whatsapp"] = from_number
                                logger.info(f"WhatsApp inyectado: {from_number}")

                            # Ejecutar
                            function_response = function_to_call(**function_args)

                            if inspect.iscoroutinefunction(function_to_call):
                                function_response = await function_response

                            logger.info(f"Resultado: {json.dumps(function_response, ensure_ascii=False)[:300]}")

                            # Guardar sample_post
                            if isinstance(function_response, dict) and "sample_post" in function_response:
                                sample_post_data = function_response.get("sample_post")
                                logger.info("Sample post detectado")

                                # Versión simplificada
                                simplified_response = {
                                    "success": function_response.get("success"),
                                    "message": function_response.get("message"),
                                    "sample_generated": True
                                }
                            else:
                                simplified_response = function_response

                            tool_results.append({
                                "type": "function",
                                "tool_call_id": tool_call_id,
                                "content": json.dumps(simplified_response, ensure_ascii=False)
                            })

                        else:
                            logger.error(f"Función no encontrada: {function_name}")
                            tool_results.append({
                                "type": "function",
                                "tool_call_id": tool_call_id,
                                "content": json.dumps({"success": False, "error": "Función no disponible"})
                            })

                    except Exception as func_error:
                        logger.error(f"Error ejecutando función: {func_error}")
                        tool_results.append({
                            "type": "function",
                            "tool_call_id": tool_call_id,
                            "content": json.dumps({"success": False, "error": str(func_error)})
                        })

                # Enviar resultados de vuelta
                second_request_body = {
                    "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                    "conversation": openai_conversation_id,
                    "input": [{
                        "role": "tool",
                        "content": tool_results
                    }]
                }

                logger.info("Enviando resultados de funciones")

                second_response_raw = await asyncio.to_thread(
                    requests.post,
                    "https://api.openai.com/v1/responses",
                    headers=headers,
                    json=second_request_body,
                    timeout=120
                )

                if second_response_raw.status_code == 200:
                    second_response_json = second_response_raw.json()
                    second_output = second_response_json.get("output", [])

                    if second_output:
                        final_content = second_output[0].get("content", [])
                        final_text = ""

                        # Extraer texto
                        for item in final_content:
                            if item.get("type") == "text":
                                final_text += item.get("text", "")

                        logger.info(f"Respuesta final: {final_text}")

                        # Construir respuesta
                        response_parts = []

                        if final_text:
                            response_parts.append({"text": {"value": final_text}})
                        else:
                            response_parts.append({"text": {"value": "Perfecto, un representante se pondrá en contacto contigo pronto."}})

                        # Agregar imagen si existe
                        if sample_post_data and sample_post_data.get("success"):
                            image_b64 = sample_post_data.get("image_base64")
                            instagram_caption = sample_post_data.get("instagram_caption", "")
                            instagram_hashtags = sample_post_data.get("instagram_hashtags", "")

                            if image_b64:
                                logger.info("Agregando imagen a la respuesta")
                                response_parts.append({
                                    "image": {
                                        "base64": image_b64,
                                        "caption": f"{instagram_caption}\n\n{instagram_hashtags}"
                                    }
                                })
                                response_parts.append({
                                    "text": {"value": "👆 Este es un ejemplo del tipo de contenido que creamos para ti."}
                                })

                        return response_parts
                    else:
                        return [{"text": {"value": "He guardado tu información. Te contactaremos pronto."}}]
                else:
                    logger.error(f"Error en segunda llamada: {second_response_raw.status_code}")
                    logger.error(f"Detalle del error: {second_response_raw.text[:500] if second_response_raw.text else 'Sin detalle'}")
                    return [{"text": {"value": "He guardado tu información. Te contactaremos pronto."}}]

            # Si no hay tool_calls, respuesta normal
            else:
                content_items = first_output.get("content", [])
                response_text = ""

                for item in content_items:
                    # Responses API usa "output_text" en lugar de "text"
                    if item.get("type") == "output_text":
                        response_text += item.get("text", "")

                logger.info(f"Respuesta recibida: {response_text}")
                return [{"text": {"value": response_text}}]

        # Fallback
        logger.error("Formato de respuesta no reconocido")
        return "Error: formato de respuesta inesperado"

    except Exception as e:
        logger.error(f"Error general: {str(e)}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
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