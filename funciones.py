# funciones.py

import os
import json
import smtplib
import feedparser
import requests
import aiohttp
import logging
import asyncio
from dotenv import load_dotenv
from twilio.rest import Client as TwilioClient
from datetime import datetime, timedelta
from database import (
    get_session,
    Thread,
    Lead,
    Patient,
    Staff,
    Appointment,
    Inventory,
    Financial,
    Feedback,
    Tour,
    Payment
)
from sqlalchemy.future import select
from sqlalchemy.exc import SQLAlchemyError
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from messaging import send_whatsapp_message
from datetime import datetime, timedelta
import asyncio
from PIL import Image
import uuid
import random      # Añadir este import
import time        # Añadir este import
import io          # Añadir este import
import re          # Añadir este import
from diffusers import FluxPipeline
import torch
from aiohttp import ClientSession
from time import sleep
from globals import current_user_phone
from io import BytesIO

# Configuración básica del logging
logging.basicConfig(
    level=logging.DEBUG,  # Puedes ajustar el nivel según tus necesidades
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.StreamHandler(),  # Puedes agregar FileHandler si quieres guardar logs en un archivo
    ]
)

# Definir un logger para este módulo
logger = logging.getLogger(__name__)


# Cargar variables de entorno
load_dotenv()


# Configuración de la API
HUGGINGFACE_API_URL = "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-dev"
HUGGINGFACE_API_TOKEN = os.getenv("HUGGINGFACE_API_TOKEN")

# Verificación de token de autenticación
if not HUGGINGFACE_API_TOKEN:
    logging.error("El token de Hugging Face no se cargó correctamente desde el archivo .env.")
else:
    logging.info(f"Token de Hugging Face cargado: {HUGGINGFACE_API_TOKEN[:5]}...")  # Mostrar solo los primeros caracteres

headers = {"Authorization": f"Bearer {HUGGINGFACE_API_TOKEN}"}

# Configuración de Twilio
twilio_account_sid = os.getenv("TWILIO_ACCOUNT_SID")
twilio_auth_token = os.getenv("TWILIO_AUTH_TOKEN")
twilio_client = TwilioClient(twilio_account_sid, twilio_auth_token)



# Configuración de Bland API
BLAND_API_KEY = os.getenv('BLAND_API_KEY')

# Directorios y URLs públicos
PUBLIC_IMAGE_DIR = "/var/www/agathoscreative/images/"
PUBLIC_IMAGE_URL = "https://agathoscreative.com/images/"

PUBLIC_MULTIMEDIA_DIR = "/var/www/agathoscreative/multimedia/"
PUBLIC_MULTIMEDIA_URL = "https://agathoscreative.com/multimedia/"

# Asegurar que el directorio público de imágenes existe
os.makedirs(PUBLIC_IMAGE_DIR, exist_ok=True)

def send_mail(to_address, subject, message_body):
    """Envía un correo electrónico usando el servidor SMTP local."""
    smtp_server = "localhost"
    port = 25
    sender_email = "samuel@brainstream.pro"
    message = MIMEMultipart()
    message["From"] = sender_email
    message["To"] = to_address
    message["Subject"] = subject
    message.attach(MIMEText(message_body, "plain"))

    try:
        server = smtplib.SMTP(smtp_server, port)
        server.sendmail(sender_email, to_address, message.as_string())
        server.quit()
        return {"success": True, "message": f"Email enviado correctamente a {to_address}"}
    except Exception as e:
        logging.error(f"Error al enviar correo: {e}")
        return {"success": False, "message": str(e)}

# Feeds RSS de varios países y temas
feeds = {
    "Rusia": [
        "https://www.rt.com/rss/",
        "https://tass.com/rss/v2.xml"
    ],
    "China": [
        "http://www.xinhuanet.com/english/rss/worldrss.xml",
        "https://www.chinadaily.com.cn/rss/china_rss.xml"
    ],
    # ... otros feeds
}

def obtener_noticias(topic):
    """Obtiene noticias de los feeds RSS del tema especificado."""
    if topic not in feeds:
        return {"error": f"No hay feeds configurados para el tema: {topic}"}

    noticias = []
    for feed_url in feeds[topic]:
        feed = feedparser.parse(feed_url)
        for entry in feed.entries[:6]:
            noticias.append({
                "titulo": entry.title,
                "resumen": entry.summary
            })
    return noticias

class BlandCallError(Exception):
    """Excepción personalizada para errores en llamadas a la API de Bland."""
    pass

def make_bland_call(phone_number, task, wait_for_greeting=True, voice="maya", language="spa"):
    """
    Realiza una llamada utilizando la API de Bland.

    Args:
        phone_number (str): El número de teléfono al cual realizar la llamada (debe incluir el prefijo internacional).
        task (str): Tarea o mensaje que se quiere realizar durante la llamada.
        wait_for_greeting (bool): Indica si la llamada debe esperar un saludo antes de ejecutar el task.
        voice (str): La voz que se utilizará para la llamada.
        language (str): El idioma en que se ejecutará la llamada.

    Returns:
        dict: La respuesta JSON de la API de Bland.

    Raises:
        BlandCallError: Si la solicitud a la API falla o devuelve un estado no exitoso.
        ValueError: Si los parámetros de entrada no son válidos.
    """
    
    # Validación básica de parámetros
    if not phone_number or not phone_number.startswith("+"):
        raise ValueError("El número de teléfono debe incluir el prefijo internacional (e.g., +1 para EE.UU.).")
    
    if not task or len(task.strip()) == 0:
        raise ValueError("La tarea no puede estar vacía.")

    # Definición de la URL y headers para la solicitud
    url = "https://api.bland.ai/v1/calls"
    headers = {
        "Authorization": f"{BLAND_API_KEY}",
        "Content-Type": "application/json"
    }

    # Construcción del payload
    payload = {
        "phone_number": phone_number,
        "task": task,
        "wait_for_greeting": wait_for_greeting,
        "voice": voice,
        "language": language,
        "model": "enhanced",
        "interruption_threshold": 100
    }

    logging.info(f"Preparando llamada a {phone_number} con la tarea: {task}")
    logging.debug(f"Payload enviado a Bland API: {json.dumps(payload, indent=2)}")

    try:
        # Realizar la solicitud POST a la API de Bland
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()  # Verifica errores HTTP (4xx, 5xx)

        # Intenta parsear la respuesta como JSON
        response_data = response.json()
        
        if response_data.get('status') != 'success':
            logging.error(f"Error al iniciar la llamada: {response_data}")
            raise BlandCallError(f"Failed to start call: {response_data}")

        logging.info(f"Llamada realizada exitosamente a {phone_number}")
        return response_data

    except requests.exceptions.RequestException as e:
        logging.error(f"Error de conexión al intentar realizar la llamada a {phone_number}: {str(e)}")
        raise BlandCallError(f"Error al conectar con la API de Bland: {str(e)}")
    
    except ValueError as ve:
        logging.error(f"Error al procesar la respuesta de la API: {str(ve)}")
        raise BlandCallError(f"Error al procesar la respuesta de la API de Bland: {str(ve)}")

# Asegurar que el directorio multimedia exista
def ensure_multimedia_directory_exists():
    """Crea el directorio de multimedia si no existe."""
    if not os.path.exists(PUBLIC_MULTIMEDIA_DIR):
        try:
            os.makedirs(PUBLIC_MULTIMEDIA_DIR)
            logging.info(f"Directorio {PUBLIC_MULTIMEDIA_DIR} creado exitosamente.")
        except Exception as e:
            logging.error(f"Error al crear el directorio {PUBLIC_MULTIMEDIA_DIR}: {e}")
            raise

# Función para enviar archivos multimedia mediante Twilio
def send_multimedia(file_name, url_base, to_number):
    """
    Envía un archivo multimedia construido dinámicamente desde los directorios públicos definidos.
    
    Args:
        file_name (str): Nombre del archivo.
        url_base (str): Base pública (e.g., PUBLIC_IMAGE_URL o PUBLIC_MULTIMEDIA_URL).
        to_number (str): Número de destino.
    
    Returns:
        dict: Resultado de la operación (éxito o error).
    """
    try:
        # Verificar que url_base y file_name sean válidos
        if not file_name or not url_base:
            raise ValueError("Debe proporcionarse 'file_name' y 'url_base'")

        # Construir la URL pública
        file_url = f"{url_base}{file_name}"
        logging.debug(f"Construida URL del archivo: {file_url}")

        # Verificar si el archivo existe y es accesible
        response = requests.head(file_url)
        logging.debug(f"Respuesta HEAD para {file_url}: {response.status_code}")

        if response.status_code != 200:
            logging.error(f"Archivo no encontrado en la URL: {file_url}")
            return {"success": False, "message": f"Archivo no encontrado en la URL: {file_url}"}

        # Enviar el archivo multimedia a través de Twilio
        message = twilio_client.messages.create(
            from_=os.getenv("TWILIO_PHONE_NUMBER"),
            to=to_number,
            media_url=[file_url]
        )

        logging.debug(f"Twilio Message SID: {message.sid}")
        return {"success": True, "message": f"Archivo {file_url} enviado exitosamente a {to_number}.", "twilio_message_sid": message.sid}

    except requests.exceptions.RequestException as req_err:
        logging.error(f"Error al verificar el archivo multimedia: {req_err}")
        return {"success": False, "message": f"Error al verificar el archivo multimedia: {req_err}"}
    except Exception as e:
        logging.error(f"Error al enviar archivo multimedia: {e}")
        return {"success": False, "message": str(e)}

def send_text_message(message_text, to_number):
    """
    Envía un mensaje de texto a través de Twilio.
    
    Args:
        message_text (str): Contenido del mensaje de texto.
        to_number (str): Número de destino (con código de país).
    
    Returns:
        dict: Resultado de la operación (éxito o error).
    """
    try:
        # Validar entradas
        if not message_text or not to_number:
            raise ValueError("Se requiere 'message_text' y 'to_number' para enviar el mensaje de texto.")

        # Enviar el mensaje de texto a través de Twilio
        message = twilio_client.messages.create(
            from_=os.getenv("TWILIO_PHONE_NUMBER"),
            to=to_number,
            body=message_text
        )

        logging.debug(f"Twilio Message SID: {message.sid}")
        return {
            "success": True,
            "message": f"Mensaje enviado exitosamente a {to_number}.",
            "twilio_message_sid": message.sid
        }

    except Exception as e:
        logging.error(f"Error al enviar mensaje de texto: {e}")
        return {
            "success": False,
            "message": str(e)
        }

def list_multimedia_files():
    """Lista los archivos multimedia disponibles en la carpeta pública."""
    try:
        ensure_multimedia_directory_exists()
        multimedia_files = os.listdir(PUBLIC_MULTIMEDIA_DIR)
        multimedia_urls = [
            f"{PUBLIC_MULTIMEDIA_URL}{file}" for file in multimedia_files
            if file.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.pdf'))
        ]
        if multimedia_urls:
            return {"success": True, "files": multimedia_urls}
        else:
            return {"success": False, "message": "No se encontraron archivos multimedia en el directorio."}
    except Exception as e:
        logging.error(f"Error al listar archivos multimedia: {e}")
        return {"success": False, "message": str(e)}

# Funciones para manejar leads en SQL
async def create_lead(name, phone, conversation_summary, email):
    """Crea un nuevo lead en la tabla 'leads'."""
    async with get_session() as session:
        try:
            new_lead = Lead(
                nombre_negocio=name,
                tipo_negocio="Sin especificar",
                descripcion=conversation_summary,
                telefono=phone,
                email=email
            )
            session.add(new_lead)
            await session.commit()
            return new_lead.id
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error creating lead: {e}")
            return None

async def update_lead(lead_id, name=None, phone=None, conversation_summary=None, email=None):
    """Actualiza los campos de un lead por su ID."""
    async with get_session() as session:
        try:
            result = await session.execute(select(Lead).filter_by(id=lead_id))
            lead = result.scalar_one_or_none()

            if not lead:
                return {"status": "failed", "error": "Lead not found"}

            if name:
                lead.nombre_negocio = name
            if phone:
                lead.telefono = phone
            if conversation_summary:
                lead.descripcion = conversation_summary
            if email:
                lead.email = email

            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error updating lead: {e}")
            return {"status": "failed"}

async def delete_lead(lead_id):
    """Elimina un lead por su ID."""
    async with get_session() as session:
        try:
            result = await session.execute(select(Lead).filter_by(id=lead_id))
            lead = result.scalar_one_or_none()

            if not lead:
                return {"status": "failed"}

            await session.delete(lead)
            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error deleting lead: {e}")
            return {"status": "failed"}

async def search_lead(name=None, phone=None, email=None, tipo_negocio=None):
    """Busca leads utilizando filtros."""
    async with get_session() as session:
        try:
            query = select(Lead)

            if name:
                query = query.filter(Lead.nombre_negocio.ilike(f"%{name}%"))
            if phone:
                query = query.filter(Lead.telefono.ilike(f"%{phone}%"))
            if email:
                query = query.filter(Lead.email.ilike(f"%{email}%"))
            if tipo_negocio:
                query = query.filter(Lead.tipo_negocio.ilike(f"%{tipo_negocio}%"))

            query = query.limit(10)
            result = await session.execute(query)
            leads = result.scalars().all()
            return [lead.to_dict() for lead in leads]
        except SQLAlchemyError as e:
            logger.error(f"Error searching leads: {e}")
            return []

# In tools.py or funciones.py
def list_images_in_public():
    """Returns a list of URLs of available images in the public directory."""
    try:
        start_time = time.time()
        logging.getLogger().info("Starting function list_images_in_public...")

        # List files in the image directory
        image_files = os.listdir(PUBLIC_IMAGE_DIR)
        
        # Create public URLs for the images
        image_urls = [
            f"{PUBLIC_IMAGE_URL}{file}" for file in image_files
            if file.lower().endswith(('.png', '.jpg', '.jpeg', '.gif'))
        ]
        
        logging.getLogger().info(f"Function list_images_in_public completed in {time.time() - start_time} seconds.")

        if image_urls:
            return {"success": True, "images": image_urls}
        else:
            return {"success": False, "message": "No images found in the directory."}
    
    except Exception as e:
        logging.getLogger().error(f"Error in list_images_in_public: {str(e)}")
        return {"success": False, "message": str(e)}

async def schedule_whatsapp_message(to_number: str, message: str, delay_seconds: int = 0, media_url: str = None):
    """
    Programa el envío de un mensaje de WhatsApp para enviarlo después de un retraso especificado.

    Args:
        to_number (str): Número de teléfono de destino en formato internacional (e.g., '+521234567890').
        message (str): Texto del mensaje a enviar.
        delay_seconds (int): Número de segundos de retraso antes de enviar el mensaje. (0 para enviar de inmediato).
        media_url (str): URL opcional de un archivo multimedia para enviar con el mensaje.
    """
    # Esperar el tiempo especificado antes de enviar el mensaje
    if delay_seconds > 0:
        await asyncio.sleep(delay_seconds)
    
    # Llamar a send_whatsapp_message para enviar el mensaje
    if media_url:
        await send_whatsapp_message(to_number, message, media_url=media_url)
    else:
        await send_whatsapp_message(to_number, message)


 #--------------------------------------------------------------------------------Dentista-------------------------------



# Funciones para manejar pacientes
async def create_patient(name, contact_info, medical_history=None):
    """Crea un nuevo paciente en la tabla 'patients'."""
    async with get_session() as session:
        try:
            import json
            new_patient = Patient(
                name=name,
                phone=contact_info.get('phone'),
                email=contact_info.get('email'),
                address=contact_info.get('address'),
                medical_history=json.dumps(medical_history or [])
            )
            session.add(new_patient)
            await session.commit()
            return new_patient.id
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error creating patient: {e}")
            return None

async def find_patient_by_name(name):
    """Busca pacientes por nombre."""
    async with get_session() as session:
        try:
            result = await session.execute(
                select(Patient).filter(Patient.name.ilike(f"{name}"))
            )
            patients = result.scalars().all()
            return [p.to_dict() for p in patients]
        except SQLAlchemyError as e:
            logger.error(f"Error finding patient: {e}")
            return []

async def get_unique_patient(name):
    """Obtiene un paciente único por nombre. Si hay múltiples, devuelve un error."""
    patients = await find_patient_by_name(name)
    if len(patients) == 1:
        return patients[0]
    elif len(patients) > 1:
        return {"error": "multiple_matches"}
    else:
        return {"error": "no_match"}

async def update_patient(name, updates):
    """Actualiza los campos de un paciente por su nombre."""
    patient = await get_unique_patient(name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}

    async with get_session() as session:
        try:
            result = await session.execute(select(Patient).filter_by(id=patient['id']))
            db_patient = result.scalar_one_or_none()
            if not db_patient:
                return {"status": "failed"}

            for key, value in updates.items():
                if hasattr(db_patient, key):
                    setattr(db_patient, key, value)

            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error updating patient: {e}")
            return {"status": "failed"}

async def delete_patient(name):
    """Elimina un paciente por su nombre."""
    patient = await get_unique_patient(name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}

    async with get_session() as session:
        try:
            result = await session.execute(select(Patient).filter_by(id=patient['id']))
            db_patient = result.scalar_one_or_none()
            if not db_patient:
                return {"status": "failed"}

            await session.delete(db_patient)
            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error deleting patient: {e}")
            return {"status": "failed"}

# Funciones para manejar el personal (doctores y empleados)

async def create_staff_member(name, role, contact_info, schedule):
    """Crea un nuevo miembro del personal en la tabla 'staff'."""
    async with get_session() as session:
        try:
            import json
            new_staff = Staff(
                name=name,
                role=role,
                phone=contact_info.get('phone'),
                email=contact_info.get('email'),
                schedule=json.dumps(schedule)
            )
            session.add(new_staff)
            await session.commit()
            return new_staff.id
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error creating staff member: {e}")
            return None

async def find_staff_member_by_name(name, role=None):
    """Busca miembros del personal por nombre y rol (opcional)."""
    async with get_session() as session:
        try:
            query = select(Staff).filter(Staff.name.ilike(f"{name}"))
            if role:
                query = query.filter(Staff.role.ilike(f"{role}"))
            result = await session.execute(query)
            staff_members = result.scalars().all()
            return [s.to_dict() for s in staff_members]
        except SQLAlchemyError as e:
            logger.error(f"Error finding staff member: {e}")
            return []

async def get_unique_staff_member(name, role=None):
    """Obtiene un miembro del personal único por nombre y rol (opcional). Si hay múltiples, devuelve un error."""
    staff_members = await find_staff_member_by_name(name, role)
    if len(staff_members) == 1:
        return staff_members[0]
    elif len(staff_members) > 1:
        return {"error": "multiple_matches"}
    else:
        return {"error": "no_match"}

async def update_staff_member(name, updates, role=None):
    """Actualiza los campos de un miembro del personal por su nombre y rol (opcional)."""
    staff_member = await get_unique_staff_member(name, role)
    if "error" in staff_member:
        return {"status": "failed", "message": "No se pudo identificar al miembro del personal."}

    async with get_session() as session:
        try:
            result = await session.execute(select(Staff).filter_by(id=staff_member['id']))
            db_staff = result.scalar_one_or_none()
            if not db_staff:
                return {"status": "failed"}

            for key, value in updates.items():
                if hasattr(db_staff, key):
                    setattr(db_staff, key, value)

            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error updating staff member: {e}")
            return {"status": "failed"}

async def delete_staff_member(name, role=None):
    """Elimina un miembro del personal por su nombre y rol (opcional)."""
    staff_member = await get_unique_staff_member(name, role)
    if "error" in staff_member:
        return {"status": "failed", "message": "No se pudo identificar al miembro del personal."}

    async with get_session() as session:
        try:
            result = await session.execute(select(Staff).filter_by(id=staff_member['id']))
            db_staff = result.scalar_one_or_none()
            if not db_staff:
                return {"status": "failed"}

            await session.delete(db_staff)
            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error deleting staff member: {e}")
            return {"status": "failed"}

async def get_unique_doctor(name):
    """Obtiene un doctor único por nombre. Si hay múltiples, devuelve un error."""
    return await get_unique_staff_member(name, role="Doctor")


# Funciones para manejar citas
async def create_appointment(patient_name, doctor_name, appointment_datetime, reason):
    """Programa una nueva cita para un paciente."""
    patient = await get_unique_patient(patient_name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}

    doctor = await get_unique_doctor(doctor_name)
    if "error" in doctor:
        return {"status": "failed", "message": "No se pudo identificar al doctor."}

    # Verificar disponibilidad del doctor en la fecha y hora solicitadas
    available = await is_doctor_available(doctor["id"], appointment_datetime)
    if not available:
        return {"status": "failed", "message": "El doctor no está disponible en ese horario."}

    async with get_session() as session:
        try:
            new_appointment = Appointment(
                patient_id=patient["id"],
                staff_id=doctor["id"],
                appointment_datetime=appointment_datetime,
                notes=reason,
                status="scheduled"
            )
            session.add(new_appointment)
            await session.commit()
            return {"status": "success", "appointment_id": new_appointment.id}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error creating appointment: {e}")
            return {"status": "failed"}

async def is_doctor_available(doctor_id, appointment_datetime):
    """Verifica si el doctor está disponible en una fecha y hora específicas."""
    async with get_session() as session:
        try:
            result = await session.execute(
                select(Appointment).filter(
                    Appointment.staff_id == doctor_id,
                    Appointment.appointment_datetime == appointment_datetime,
                    Appointment.status == "scheduled"
                )
            )
            existing_appointment = result.scalar_one_or_none()
            return existing_appointment is None
        except SQLAlchemyError as e:
            logger.error(f"Error checking doctor availability: {e}")
            return False

async def update_appointment(patient_name, appointment_datetime, updates):
    """Actualiza una cita existente."""
    patient = await get_unique_patient(patient_name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}

    async with get_session() as session:
        try:
            result = await session.execute(
                select(Appointment).filter(
                    Appointment.patient_id == patient["id"],
                    Appointment.appointment_datetime == appointment_datetime
                )
            )
            appointment = result.scalar_one_or_none()
            if not appointment:
                return {"status": "failed", "message": "No se encontró la cita especificada."}

            for key, value in updates.items():
                if hasattr(appointment, key):
                    setattr(appointment, key, value)

            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error updating appointment: {e}")
            return {"status": "failed"}

async def delete_appointment(patient_name, appointment_datetime):
    """Elimina una cita existente."""
    patient = await get_unique_patient(patient_name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}

    async with get_session() as session:
        try:
            result = await session.execute(
                select(Appointment).filter(
                    Appointment.patient_id == patient["id"],
                    Appointment.appointment_datetime == appointment_datetime
                )
            )
            appointment = result.scalar_one_or_none()
            if not appointment:
                return {"status": "failed"}

            await session.delete(appointment)
            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error deleting appointment: {e}")
            return {"status": "failed"}

async def find_appointments(patient_name=None, doctor_name=None, date_range=None):
    """Busca citas utilizando filtros."""
    async with get_session() as session:
        try:
            query = select(Appointment)

            if patient_name:
                patient = await get_unique_patient(patient_name)
                if "error" in patient:
                    return {"status": "failed", "message": "No se pudo identificar al paciente."}
                query = query.filter(Appointment.patient_id == patient["id"])

            if doctor_name:
                doctor = await get_unique_doctor(doctor_name)
                if "error" in doctor:
                    return {"status": "failed", "message": "No se pudo identificar al doctor."}
                query = query.filter(Appointment.staff_id == doctor["id"])

            if date_range:
                query = query.filter(
                    Appointment.appointment_datetime >= date_range["start"],
                    Appointment.appointment_datetime <= date_range["end"]
                )

            result = await session.execute(query)
            appointments = result.scalars().all()
            return [a.to_dict() for a in appointments]
        except SQLAlchemyError as e:
            logger.error(f"Error finding appointments: {e}")
            return []

# Funciones para manejar el inventario
async def add_inventory_item(name, quantity, threshold, supplier_info=None):
    """Agrega un nuevo artículo al inventario."""
    async with get_session() as session:
        try:
            new_item = Inventory(
                name=name,
                quantity=quantity,
                threshold=threshold
            )
            session.add(new_item)
            await session.commit()
            return new_item.id
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error adding inventory item: {e}")
            return None

async def update_inventory_item(name, updates):
    """Actualiza un artículo del inventario por su nombre."""
    async with get_session() as session:
        try:
            result = await session.execute(
                select(Inventory).filter(Inventory.name.ilike(f"{name}"))
            )
            item = result.scalar_one_or_none()
            if not item:
                return {"status": "failed", "message": "Artículo no encontrado en el inventario."}

            for key, value in updates.items():
                if hasattr(item, key):
                    setattr(item, key, value)

            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error updating inventory item: {e}")
            return {"status": "failed"}

async def delete_inventory_item(name):
    """Elimina un artículo del inventario por su nombre."""
    async with get_session() as session:
        try:
            result = await session.execute(
                select(Inventory).filter(Inventory.name.ilike(f"{name}"))
            )
            item = result.scalar_one_or_none()
            if not item:
                return {"status": "failed"}

            await session.delete(item)
            await session.commit()
            return {"status": "success"}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error deleting inventory item: {e}")
            return {"status": "failed"}

async def check_inventory_levels():
    """Verifica los niveles de inventario y devuelve los artículos con bajo stock."""
    async with get_session() as session:
        try:
            result = await session.execute(
                select(Inventory).filter(Inventory.quantity <= Inventory.threshold)
            )
            low_stock_items = result.scalars().all()
            return [item.to_dict() for item in low_stock_items]
        except SQLAlchemyError as e:
            logger.error(f"Error checking inventory levels: {e}")
            return []

# Funciones para manejar registros financieros
async def record_transaction(amount, transaction_type, description):
    """Registra una transacción financiera."""
    async with get_session() as session:
        try:
            new_transaction = Financial(
                amount=amount,
                transaction_type=transaction_type,  # 'income' o 'expense'
                description=description
            )
            session.add(new_transaction)
            await session.commit()
            return new_transaction.id
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error recording transaction: {e}")
            return None

async def generate_financial_report(start_date, end_date):
    """Genera un reporte financiero entre dos fechas."""
    async with get_session() as session:
        try:
            from sqlalchemy import func
            # Convierte las fechas de string ISO8601 a objetos datetime si son strings
            if isinstance(start_date, str):
                start_date = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
            if isinstance(end_date, str):
                end_date = datetime.fromisoformat(end_date.replace("Z", "+00:00"))

            # Query para agrupar por tipo y sumar los montos
            result = await session.execute(
                select(
                    Financial.transaction_type,
                    func.sum(Financial.amount).label('total')
                ).filter(
                    Financial.date_created >= start_date,
                    Financial.date_created <= end_date
                ).group_by(Financial.transaction_type)
            )

            rows = result.all()
            report = {row.transaction_type: row.total for row in rows}
            return report
        except SQLAlchemyError as e:
            logger.error(f"Error generating financial report: {e}")
            return {}

# Funciones para generar indicadores clave de rendimiento (KPIs)
async def calculate_occupancy_rate(start_date, end_date):
    """Calcula la tasa de ocupación de los consultorios en un rango de fechas."""
    total_slots = await get_total_available_slots(start_date, end_date)

    async with get_session() as session:
        try:
            from sqlalchemy import func
            result = await session.execute(
                select(func.count(Appointment.id)).filter(
                    Appointment.appointment_datetime >= start_date,
                    Appointment.appointment_datetime <= end_date,
                    Appointment.status == "scheduled"
                )
            )
            booked_slots = result.scalar()
            occupancy_rate = (booked_slots / total_slots) * 100 if total_slots > 0 else 0
            return occupancy_rate
        except SQLAlchemyError as e:
            logger.error(f"Error calculating occupancy rate: {e}")
            return 0

async def get_total_available_slots(start_date, end_date):
    """Calcula el total de espacios disponibles para citas en un rango de fechas."""
    async with get_session() as session:
        try:
            from sqlalchemy import func
            # Suponiendo que cada doctor trabaja 8 horas al día, con citas de 1 hora
            total_hours = 8
            slot_duration = 1  # Duración de cada cita en horas

            result = await session.execute(
                select(func.count(Staff.id)).filter(Staff.role == "Doctor")
            )
            num_doctors = result.scalar()
            num_days = (end_date - start_date).days + 1
            total_slots = total_hours / slot_duration * num_doctors * num_days
            return total_slots
        except SQLAlchemyError as e:
            logger.error(f"Error getting total available slots: {e}")
            return 0

async def get_most_common_treatments():
    """Obtiene los tratamientos más comunes realizados."""
    async with get_session() as session:
        try:
            from sqlalchemy import func
            result = await session.execute(
                select(
                    Appointment.notes.label('reason'),
                    func.count(Appointment.id).label('count')
                ).filter(
                    Appointment.notes.isnot(None)
                ).group_by(Appointment.notes).order_by(
                    func.count(Appointment.id).desc()
                ).limit(5)
            )

            rows = result.all()
            return [{"_id": row.reason, "count": row.count} for row in rows]
        except SQLAlchemyError as e:
            logger.error(f"Error getting most common treatments: {e}")
            return []

# Función para enviar recordatorios de citas
async def send_appointment_reminders():
    """Envía recordatorios de citas programadas para el siguiente día."""
    tomorrow = datetime.now() + timedelta(days=1)
    start_of_day = datetime.combine(tomorrow.date(), datetime.min.time())
    end_of_day = datetime.combine(tomorrow.date(), datetime.max.time())

    async with get_session() as session:
        try:
            result = await session.execute(
                select(Appointment).filter(
                    Appointment.appointment_datetime >= start_of_day,
                    Appointment.appointment_datetime <= end_of_day,
                    Appointment.status == "scheduled"
                )
            )
            appointments = result.scalars().all()

            for appointment in appointments:
                # Obtener el paciente relacionado
                patient_result = await session.execute(
                    select(Patient).filter_by(id=appointment.patient_id)
                )
                patient = patient_result.scalar_one_or_none()

                if patient and patient.phone:
                    message = f"Hola {patient.name}, te recordamos tu cita mañana a las {appointment.appointment_datetime.strftime('%H:%M')}."
                    await schedule_whatsapp_message(patient.phone, message)
        except SQLAlchemyError as e:
            logger.error(f"Error sending appointment reminders: {e}")



#---------------------------------Multimedia

# Actualiza la función schedule_whatsapp_message si es necesario
async def schedule_whatsapp_message(to_number: str, message: str, delay_seconds: int = 0, media_url: str = None):
    """Programa el envío de un mensaje de WhatsApp después de un retraso especificado."""
    if delay_seconds > 0:
        await asyncio.sleep(delay_seconds)

    await send_whatsapp_message(to_number, message, media_url=media_url)

def validate_generate_video_params(params):
    required_fields = ["prompt", "duration", "aspect_ratio", "to_number"]
    missing_fields = [field for field in required_fields if field not in params]
    if missing_fields:
        raise ValueError(f"Faltan los siguientes campos obligatorios: {', '.join(missing_fields)}")
    
    # Validación del formato de 'to_number'
    if not re.match(r'^\+\d{10,15}$', params["to_number"]):
        raise ValueError("El número de teléfono debe estar en formato internacional (ejemplo: +521234567890).")
    
    return True

def handle_user_request(request):
    data = request.json()
    
    try:
        validate_generate_video_params(data)
    except ValueError as ve:
        logger.error(f"Validación fallida: {ve}")
        return {"error": str(ve)}
    
    prompt = data.get("prompt")
    duration = data.get("duration")
    aspect_ratio = data.get("aspect_ratio")
    camera_control = data.get("camera_control", {})
    cfg_scale = data.get("cfg_scale", 1)
    to_number = data.get("to_number")
    
    # Llamar a generate_video con todos los parámetros necesarios
    result = generate_video(
        prompt=prompt,
        duration=duration,
        aspect_ratio=aspect_ratio,
        camera_control=camera_control,
        cfg_scale=cfg_scale,
        to_number=to_number
    )
    
    return result

def generate_video(**config):
    to_number = config.pop('to_number', None)
    if not to_number:
        logger.error("El parámetro 'to_number' es obligatorio.")
        return {"error": "El parámetro 'to_number' es obligatorio."}
    
    # Validar que 'prompt' esté presente
    if 'prompt' not in config:
        logger.error("El parámetro 'prompt' es obligatorio.")
        return {"error": "El parámetro 'prompt' es obligatorio."}

    # Cargar la clave de la API de Kling desde el archivo .env
    api_key = os.getenv("KLING_API_KEY")
    if not api_key:
        logger.error("La clave de la API de Kling no está definida en el archivo .env")
        raise EnvironmentError("La clave de la API de Kling no está definida en el archivo .env")
    logger.debug("Clave de la API cargada correctamente.")

    # URL de la API de Kling para la generación de videos
    api_url = "https://api.klingai.com/v1/videos/text2video"

    # Configurar los headers para la solicitud
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }

    # Log detallado de los parámetros de configuración
    logger.debug(f"Preparando solicitud para la API de Kling en {api_url} con los siguientes parámetros de configuración:")
    for key, value in config.items():
        logger.debug(f"{key}: {value}")

    try:
        # Realizar la solicitud POST a la API de Kling con `config` como JSON
        logger.info("Iniciando solicitud POST a la API de Kling para generar video.")
        response = requests.post(api_url, json=config, headers=headers)
        response.raise_for_status()  # Verifica si hubo algún error en la solicitud

        # Registro de la respuesta en caso de éxito
        logger.info("Solicitud a la API de Kling completada exitosamente.")
        response_data = response.json()
        logger.debug("Respuesta de la API de Kling:")
        logger.debug(response_data)

        # Suponiendo que 'video_url' está en la respuesta
        video_url = response_data.get('video_url')
        if not video_url:
            logger.error("La respuesta de la API no contiene 'video_url'.")
            return {"error": "La respuesta de la API no contiene 'video_url'."}
        
        # Descargar el video
        video_response = requests.get(video_url)
        video_response.raise_for_status()
        video_content = video_response.content

        # Generar un nombre de archivo único
        video_filename = f"video_{uuid.uuid4().hex}.mp4"
        video_path = os.path.join(PUBLIC_MULTIMEDIA_DIR, video_filename)

        # Guardar el video en el directorio público
        with open(video_path, 'wb') as f:
            f.write(video_content)
        logger.info(f"Video guardado en {video_path}")

        # Enviar el video mediante send_multimedia
        send_response = send_multimedia(video_filename, to_number)
        return {"success": True, "send_response": send_response}

    except requests.exceptions.HTTPError as http_err:
        logger.error(f"HTTP error al llamar a la API de Kling: {http_err} - Código de estado: {response.status_code}")
        logger.debug(f"Contenido de la respuesta en caso de error: {response.text}")
        return {"error": f"HTTP error: {str(http_err)}", "status_code": response.status_code}

    except requests.exceptions.ConnectionError as conn_err:
        logger.error(f"Error de conexión al intentar acceder a la API de Kling: {str(conn_err)}")
        return {"error": "Connection error", "details": str(conn_err)}

    except requests.exceptions.Timeout as timeout_err:
        logger.error(f"Timeout en la solicitud a la API de Kling: {str(timeout_err)}")
        return {"error": "Timeout error", "details": str(timeout_err)}

    except requests.exceptions.RequestException as req_err:
        logger.error(f"Error en la solicitud a la API de Kling: {str(req_err)}")
        return {"error": "Request error", "details": str(req_err)}

    except Exception as e:
        logger.error(f"Error inesperado: {e}")
        return {"error": f"Error inesperado: {str(e)}"}


async def query_image_async(prompt, width=512, height=512, guidance_scale=7.5, num_inference_steps=50, seed=None):
    """
    Genera una imagen a partir de un texto usando la API de Hugging Face de forma asincrónica.
    Asigna un valor predeterminado a 'seed' si no se proporciona.
    """
    # Asignar un seed aleatorio si no se proporciona
    if seed is None:
        seed = random.randint(0, 2**32 - 1)

    # Construir el payload según la documentación de la API
    payload = {
        "inputs": prompt,
        "parameters": {
            "guidance_scale": guidance_scale,
            "num_inference_steps": num_inference_steps,
            "target_size": {"width": width, "height": height},
            "seed": seed
        }
    }

    # Registrar el payload para depuración
    logger.debug(f"Payload enviado a la API: {payload}")

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(API_URL, headers=headers, json=payload) as response:
                if response.status == 200:
                    image_bytes = await response.read()
                    logger.info("Imagen generada exitosamente.")
                    return image_bytes
                elif response.status == 503:
                    logger.error("Modelo no disponible temporalmente (503).")
                    return {"success": False, "error": "Modelo no disponible. Intenta de nuevo más tarde."}
                else:
                    error_message = await response.text()
                    logger.error(f"Error en la generación de imagen: {response.status}, {error_message}")
                    return {"success": False, "error": f"Error en la API: {error_message}"}
    except aiohttp.ClientError as e:
        logger.error(f"Error de conexión a la API: {e}")
        return {"success": False, "error": "Error de conexión a la API de Hugging Face."}

async def save_image_to_public(image_bytes):
    """
    Guarda una imagen en el directorio público como archivo .jpg y devuelve la URL pública.
    """
    try:
        # Convertir bytes en imagen usando PIL
        image = Image.open(io.BytesIO(image_bytes))

        # Generar un nombre de archivo único y definir ruta .jpg
        filename = f"image_{uuid.uuid4().hex}_{datetime.now().strftime('%Y%m%d%H%M%S')}.jpg"
        image_path = os.path.join(PUBLIC_IMAGE_DIR, filename)

        # Guardar la imagen en formato JPEG en el directorio público
        image = image.convert("RGB")  # Asegurar que la imagen esté en modo RGB para formato JPEG
        image.save(image_path, format="JPEG")

        # Devolver la URL pública de la imagen
        public_url = f"{PUBLIC_IMAGE_URL}{filename}"
        logger.info(f"Imagen guardada en {public_url}")
        return {"success": True, "url": public_url}

    except IOError as e:
        logger.error(f"Error al guardar la imagen: {e}")
        return {"success": False, "error": "Error al guardar la imagen generada."}

import random
import logging

logger = logging.getLogger(__name__)


async def generar_imagen(prompt, guidance_scale=7.5, width=1024, height=1024, seed=None, max_retries=3, timeout=240):
    """
    Genera una imagen basada en un prompt usando la API de Hugging Face con manejo de errores y reintentos.

    Args:
        prompt (str): Descripción de la escena.
        guidance_scale (float): Escala de fidelidad al prompt.
        width (int): Ancho de la imagen.
        height (int): Alto de la imagen.
        seed (int): Semilla para generación reproducible.
        max_retries (int): Número máximo de intentos en caso de error.
        timeout (int): Tiempo límite de la solicitud en segundos.

    Returns:
        Image | None: Imagen generada si es exitosa, o None si falla.
    """
    headers = {
        "Authorization": f"Bearer {HUGGINGFACE_API_TOKEN}",
        "Content-Type": "application/json"
    }

    if seed is None:
        seed = random.randint(0, 2**32 - 1)

    payload = {
        "inputs": prompt,
        "parameters": {
            "width": width,
            "height": height,
            "guidance_scale": guidance_scale,
            "seed": seed
        }
    }

    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"Solicitud a la API (Intento {attempt}/{max_retries}) para el prompt: {prompt}")
            response = requests.post(HUGGINGFACE_API_URL, headers=headers, json=payload, timeout=timeout)

            if response.status_code == 200:
                logger.info("Imagen generada correctamente.")
                return Image.open(BytesIO(response.content))
            elif response.status_code == 429:
                logger.warning(f"Límite de solicitudes excedido. Reintentando en {10 * attempt} segundos...")
                sleep(10 * attempt)
            elif response.status_code == 503:
                logger.warning(f"Servicio no disponible. Reintentando en {15 * attempt} segundos...")
                sleep(15 * attempt)
            elif response.status_code == 500 and "Model too busy" in response.text:
                logger.warning(f"Modelo ocupado. Reintentando en {10 * attempt} segundos...")
                sleep(10 * attempt)
            else:
                logger.error(f"Error al generar la imagen: {response.status_code}, {response.text}")
                return None
        except requests.exceptions.Timeout:
            logger.warning(f"La solicitud excedió el tiempo límite. Reintentando en {10 * attempt} segundos...")
            sleep(10 * attempt)
        except Exception as e:
            logger.error(f"Error inesperado: {e}")

    logger.error(f"Fallo persistente al generar '{prompt}'. Se agotaron los intentos.")
    return None

async def imaginar_una_escena(prompt, guidance_scale=7.5, width=1920, height=1080, seed=None, filename=None, to_number=None):
    """
    Genera una imagen basada en un prompt, guarda la imagen en la ruta pública local y la envía como multimedia.

    Args:
        prompt (str): Descripción para generar la imagen.
        guidance_scale (float): Escala de fidelidad al prompt.
        width (int): Ancho de la imagen.
        height (int): Alto de la imagen.
        seed (int): Semilla para la generación reproducible.
        filename (str): Nombre de archivo opcional para guardar la imagen.

    Returns:
        dict: Resultado de la operación.
    """
    try:
        logger.info(f"Generando imagen para el prompt: {prompt}")
        image = await generar_imagen(prompt, guidance_scale, width, height, seed)

        if image is None:
            return {"success": False, "error": "No se pudo generar la imagen después de varios intentos."}

        # Generar un nombre de archivo único si no se proporciona
        if not filename:
            filename = f"scene_{uuid.uuid4().hex}.jpg"

        # Guardar la imagen en la carpeta pública
        local_path = os.path.join(PUBLIC_MULTIMEDIA_DIR, filename)
        image.save(local_path, format="JPEG")
        public_url = f"{PUBLIC_MULTIMEDIA_URL}{filename}"
        logger.info(f"Imagen guardada en {public_url}")

        # Llamar a send_multimedia usando la ruta local del archivo
        logger.info("Llamando a send_multimedia para enviar la imagen...")
        send_response = send_multimedia(filename, to_number)  # Pasa solo el nombre del archivo

        if send_response.get("success"):
            return {"success": True, "url": public_url, "twilio_message_sid": send_response.get("twilio_message_sid")}
            #return {"success": True, "twilio_message_sid": send_response.get("twilio_message_sid")}
        else:
            return {"success": False, "error": send_response['message']}
    except Exception as e:
        logger.exception(f"Error inesperado al generar o enviar la imagen: {e}")
        return {"success": False, "error": str(e)}

async def create_payment(to_number, amount, payment_method, media_url, message_sid, additional_info=None):
    """
    Registra un pago para un usuario especificado por su número de teléfono.
    - Guarda el registro con el número, monto, método, y URL pública de la imagen.
    - Añade un timestamp e identificador único.
    """
    from database import User

    async with get_session() as session:
        try:
            # Buscar el usuario por número de teléfono
            result = await session.execute(
                select(User).filter_by(phone_number=to_number)
            )
            user = result.scalar_one_or_none()

            if not user:
                logger.warning(f"Usuario no encontrado para el número {to_number}")
                return {"success": False, "error": "Usuario no encontrado"}

            # Crear un identificador único para el pago
            payment_id = str(uuid.uuid4())

            # Crear el registro de pago
            new_payment = Payment(
                user_id=user.id,
                payment_method=payment_method,
                payment_id=payment_id,
                payment_proof=media_url,
                amount=amount,
                status="pending",
                payment_description=str(additional_info) if additional_info else None
            )

            session.add(new_payment)
            await session.commit()

            return {"success": True, "payment_id": payment_id}
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error creating payment: {e}")
            return {"success": False, "error": "Error al guardar el pago"}


    #------------------------Feedback

    # Crear feedback
async def create_feedback(user_phone, rating=None, comments=None):
    """
    Crear un nuevo feedback en la tabla 'feedback'.

    :param user_phone: Número de teléfono del usuario
    :param rating: Calificación del usuario (opcional)
    :param comments: Comentarios del usuario (opcional)
    :return: ID del feedback creado
    """
    async with get_session() as session:
        try:
            new_feedback = Feedback(
                user_phone=user_phone,
                rating=rating,
                comments=comments
            )
            session.add(new_feedback)
            await session.commit()
            return new_feedback.id
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error creating feedback: {e}")
            return None
#-----------------------------Cruceros



async def guardar_datos(nombre_crucero, compania_crucero, fecha_llegada, fecha_partida, numero_pasajeros, categoria_tour, tipo_tour, idioma_guia, ubicacion_llegada, requerimientos_especiales):
    """
    Guarda los datos recopilados de la reserva del tour en Cozumel en la base de datos.

    :param nombre_crucero: Nombre del crucero
    :param compania_crucero: Nombre de la compañía propietaria u operadora del crucero
    :param fecha_llegada: Fecha y hora de llegada a Cozumel (formato ISO8601 recomendado)
    :param fecha_partida: Fecha y hora de partida de Cozumel (formato ISO8601 recomendado)
    :param numero_pasajeros: Número de pasajeros interesados en el tour
    :param categoria_tour: Categoría del tour seleccionado (ej. 'Aventura acuática', 'Cultural e histórico', 'Compras y relajación')
    :param tipo_tour: Tipo de tour específico dentro de la categoría elegida
    :param idioma_guia: Idioma requerido para el guía (ej. 'español', 'inglés', 'francés')
    :param ubicacion_llegada: Ubicación o punto específico en Cozumel donde llegará el crucero (ej. nombre del muelle)
    :param requerimientos_especiales: Cualquier requerimiento, restricción o necesidad especial
    :return: El ID insertado si se guardó con éxito, None si no se pudo guardar.
    """
    import json

    async with get_session() as session:
        try:
            # Preparar los datos como JSON
            tour_data = {
                "nombre_crucero": nombre_crucero,
                "compania_crucero": compania_crucero,
                "fecha_llegada": str(fecha_llegada),
                "fecha_partida": str(fecha_partida),
                "numero_pasajeros": numero_pasajeros,
                "categoria_tour": categoria_tour,
                "tipo_tour": tipo_tour,
                "idioma_guia": idioma_guia,
                "ubicacion_llegada": ubicacion_llegada,
                "requerimientos_especiales": requerimientos_especiales
            }

            # Convertir fecha_llegada a datetime si es string
            tour_date = None
            if fecha_llegada:
                if isinstance(fecha_llegada, str):
                    try:
                        tour_date = datetime.fromisoformat(fecha_llegada.replace("Z", "+00:00"))
                    except:
                        tour_date = None
                elif isinstance(fecha_llegada, datetime):
                    tour_date = fecha_llegada

            new_tour = Tour(
                title=f"Tour {nombre_crucero}",
                description=f"{categoria_tour} - {tipo_tour}",
                location=ubicacion_llegada,
                date=tour_date,
                data=json.dumps(tour_data)
            )

            session.add(new_tour)
            await session.commit()
            return new_tour.id
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error saving tour data: {e}")
            return None
