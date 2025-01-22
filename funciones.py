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
from pymongo import MongoClient
from bson.objectid import ObjectId
from datetime import datetime, timedelta
from database import get_session, Thread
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

# Conexión a MongoDB
mongo_client = MongoClient(os.getenv("MONGODB_URI"))
db = mongo_client.get_database("CosmicMind")  # Esto debe coincidir con tu URI
leads_collection = db.leads  # Asegúrate de que esta colección exista
payments_collection = db.get_collection("payments")  # Crear o usar la colección `payments
feedback_collection = db.get_collection("feedback")  # Crear o usar la colección `payments`
tours_collection = db.get_collection("tours")  # Asegúrate de que exista la colección 'tours' en tu base de datos.



# Configuración de Bland API
BLAND_API_KEY = os.getenv('BLAND_API_KEY')

# Directorios y URLs públicos
PUBLIC_IMAGE_DIR = "/var/www/calaita/images/"
PUBLIC_IMAGE_URL = "https://calaita.mx/images/"

PUBLIC_MULTIMEDIA_DIR = "/var/www/calaita/multimedia/"
PUBLIC_MULTIMEDIA_URL = "https://calaita.mx/multimedia/"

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

# Funciones para manejar leads en MongoDB
def create_lead(name, phone, conversation_summary, email):
    """Crea un nuevo lead en la colección 'leads'."""
    lead = {
        "nombre_negocio": name,
        "tipo_negocio": "Sin especificar",
        "descripcion": conversation_summary,
        "datos_contacto": {
            "telefono": phone,
            "email": email,
        },
        "fecha_creacion": datetime.now()
    }
    
    result = leads_collection.insert_one(lead)
    return str(result.inserted_id) if result.acknowledged else None

def update_lead(lead_id, name=None, phone=None, conversation_summary=None, email=None):
    """Actualiza los campos de un lead por su ID."""
    fields_to_update = {}
    
    if name:
        fields_to_update["nombre_negocio"] = name
    if phone:
        fields_to_update["datos_contacto.telefono"] = phone
    if conversation_summary:
        fields_to_update["descripcion"] = conversation_summary
    if email:
        fields_to_update["datos_contacto.email"] = email

    if not fields_to_update:
        return {"error": "No hay campos para actualizar"}

    result = leads_collection.update_one(
        {"_id": ObjectId(lead_id)},
        {"$set": fields_to_update}
    )
    
    return {"status": "success"} if result.modified_count > 0 else {"status": "failed"}

def delete_lead(lead_id):
    """Elimina un lead por su ID."""
    result = leads_collection.delete_one({"_id": ObjectId(lead_id)})
    return {"status": "success"} if result.deleted_count > 0 else {"status": "failed"}

def search_lead(name=None, phone=None, email=None, tipo_negocio=None):
    """Busca leads utilizando filtros."""
    query = {}
    
    if name:
        query["nombre_negocio"] = {"$regex": name, "$options": "i"}
    if phone:
        query["datos_contacto.telefono"] = {"$regex": phone, "$options": "i"}
    if email:
        query["datos_contacto.email"] = {"$regex": email, "$options": "i"}
    if tipo_negocio:
        query["tipo_negocio"] = {"$regex": tipo_negocio, "$options": "i"}
    
    leads = leads_collection.find(query).limit(10)
    return list(leads)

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

 # Conexión a nuevas colecciones en MongoDB
patients_collection = db.patients
appointments_collection = db.appointments
staff_collection = db.staff
inventory_collection = db.inventory
financials_collection = db.financials



# Funciones para manejar pacientes
def create_patient(name, contact_info, medical_history=None):
    """Crea un nuevo paciente en la colección 'patients'."""
    patient = {
        "name": name,
        "contact_info": contact_info,  # Diccionario con teléfono, email, dirección
        "medical_history": medical_history or [],  # Lista de registros médicos
        "date_created": datetime.now()
    }
    result = patients_collection.insert_one(patient)
    return str(result.inserted_id) if result.acknowledged else None

def find_patient_by_name(name):
    """Busca pacientes por nombre."""
    patients = list(patients_collection.find({"name": {"$regex": f"^{name}$", "$options": "i"}}))
    return patients

def get_unique_patient(name):
    """Obtiene un paciente único por nombre. Si hay múltiples, devuelve un error."""
    patients = find_patient_by_name(name)
    if len(patients) == 1:
        return patients[0]
    elif len(patients) > 1:
        return {"error": "multiple_matches"}
    else:
        return {"error": "no_match"}

def update_patient(name, updates):
    """Actualiza los campos de un paciente por su nombre."""
    patient = get_unique_patient(name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}
    result = patients_collection.update_one(
        {"_id": patient["_id"]},
        {"$set": updates}
    )
    return {"status": "success"} if result.modified_count > 0 else {"status": "failed"}

def delete_patient(name):
    """Elimina un paciente por su nombre."""
    patient = get_unique_patient(name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}
    result = patients_collection.delete_one({"_id": patient["_id"]})
    return {"status": "success"} if result.deleted_count > 0 else {"status": "failed"}

# Funciones para manejar el personal (doctores y empleados)

def create_staff_member(name, role, contact_info, schedule):
    """Crea un nuevo miembro del personal en la colección 'staff'."""
    staff_member = {
        "name": name,
        "role": role,
        "contact_info": contact_info,  # Diccionario con teléfono, email, dirección
        "schedule": schedule,          # Horario de trabajo
        "date_created": datetime.now()
    }
    result = staff_collection.insert_one(staff_member)
    return str(result.inserted_id) if result.acknowledged else None

def find_staff_member_by_name(name, role=None):
    """Busca miembros del personal por nombre y rol (opcional)."""
    query = {"name": {"$regex": f"^{name}$", "$options": "i"}}
    if role:
        query["role"] = {"$regex": f"^{role}$", "$options": "i"}
    staff_members = list(staff_collection.find(query))
    return staff_members

def get_unique_staff_member(name, role=None):
    """Obtiene un miembro del personal único por nombre y rol (opcional). Si hay múltiples, devuelve un error."""
    staff_members = find_staff_member_by_name(name, role)
    if len(staff_members) == 1:
        return staff_members[0]
    elif len(staff_members) > 1:
        return {"error": "multiple_matches"}
    else:
        return {"error": "no_match"}

def update_staff_member(name, updates, role=None):
    """Actualiza los campos de un miembro del personal por su nombre y rol (opcional)."""
    staff_member = get_unique_staff_member(name, role)
    if "error" in staff_member:
        return {"status": "failed", "message": "No se pudo identificar al miembro del personal."}
    result = staff_collection.update_one(
        {"_id": staff_member["_id"]},
        {"$set": updates}
    )
    return {"status": "success"} if result.modified_count > 0 else {"status": "failed"}

def delete_staff_member(name, role=None):
    """Elimina un miembro del personal por su nombre y rol (opcional)."""
    staff_member = get_unique_staff_member(name, role)
    if "error" in staff_member:
        return {"status": "failed", "message": "No se pudo identificar al miembro del personal."}
    result = staff_collection.delete_one({"_id": staff_member["_id"]})
    return {"status": "success"} if result.deleted_count > 0 else {"status": "failed"}

def get_unique_doctor(name):
    """Obtiene un doctor único por nombre. Si hay múltiples, devuelve un error."""
    return get_unique_staff_member(name, role="Doctor")


# Funciones para manejar citas
def create_appointment(patient_name, doctor_name, appointment_datetime, reason):
    """Programa una nueva cita para un paciente."""
    patient = get_unique_patient(patient_name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}

    doctor = get_unique_doctor(doctor_name)
    if "error" in doctor:
        return {"status": "failed", "message": "No se pudo identificar al doctor."}

    # Verificar disponibilidad del doctor en la fecha y hora solicitadas
    if not is_doctor_available(doctor["_id"], appointment_datetime):
        return {"status": "failed", "message": "El doctor no está disponible en ese horario."}

    appointment = {
        "patient_id": patient["_id"],
        "doctor_id": doctor["_id"],
        "appointment_datetime": appointment_datetime,
        "reason": reason,
        "status": "scheduled",
        "date_created": datetime.now()
    }
    result = appointments_collection.insert_one(appointment)
    return {"status": "success", "appointment_id": str(result.inserted_id)} if result.acknowledged else {"status": "failed"}

def is_doctor_available(doctor_id, appointment_datetime):
    """Verifica si el doctor está disponible en una fecha y hora específicas."""
    existing_appointment = appointments_collection.find_one({
        "doctor_id": doctor_id,
        "appointment_datetime": appointment_datetime,
        "status": "scheduled"
    })
    return existing_appointment is None

def update_appointment(patient_name, appointment_datetime, updates):
    """Actualiza una cita existente."""
    patient = get_unique_patient(patient_name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}

    appointment = appointments_collection.find_one({
        "patient_id": patient["_id"],
        "appointment_datetime": appointment_datetime
    })
    if not appointment:
        return {"status": "failed", "message": "No se encontró la cita especificada."}

    result = appointments_collection.update_one(
        {"_id": appointment["_id"]},
        {"$set": updates}
    )
    return {"status": "success"} if result.modified_count > 0 else {"status": "failed"}

def delete_appointment(patient_name, appointment_datetime):
    """Elimina una cita existente."""
    patient = get_unique_patient(patient_name)
    if "error" in patient:
        return {"status": "failed", "message": "No se pudo identificar al paciente."}

    result = appointments_collection.delete_one({
        "patient_id": patient["_id"],
        "appointment_datetime": appointment_datetime
    })
    return {"status": "success"} if result.deleted_count > 0 else {"status": "failed"}

def find_appointments(patient_name=None, doctor_name=None, date_range=None):
    """Busca citas utilizando filtros."""
    query = {}
    if patient_name:
        patient = get_unique_patient(patient_name)
        if "error" in patient:
            return {"status": "failed", "message": "No se pudo identificar al paciente."}
        query["patient_id"] = patient["_id"]

    if doctor_name:
        doctor = get_unique_doctor(doctor_name)
        if "error" in doctor:
            return {"status": "failed", "message": "No se pudo identificar al doctor."}
        query["doctor_id"] = doctor["_id"]

    if date_range:
        query["appointment_datetime"] = {"$gte": date_range["start"], "$lte": date_range["end"]}

    appointments = list(appointments_collection.find(query))
    return appointments

# Funciones para manejar el inventario
def add_inventory_item(name, quantity, threshold, supplier_info):
    """Agrega un nuevo artículo al inventario."""
    item = {
        "name": name,
        "quantity": quantity,
        "threshold": threshold,
        "supplier_info": supplier_info,
        "date_added": datetime.now()
    }
    result = inventory_collection.insert_one(item)
    return str(result.inserted_id) if result.acknowledged else None

def update_inventory_item(name, updates):
    """Actualiza un artículo del inventario por su nombre."""
    item = inventory_collection.find_one({"name": {"$regex": f"^{name}$", "$options": "i"}})
    if not item:
        return {"status": "failed", "message": "Artículo no encontrado en el inventario."}
    result = inventory_collection.update_one(
        {"_id": item["_id"]},
        {"$set": updates}
    )
    return {"status": "success"} if result.modified_count > 0 else {"status": "failed"}

def delete_inventory_item(name):
    """Elimina un artículo del inventario por su nombre."""
    result = inventory_collection.delete_one({"name": {"$regex": f"^{name}$", "$options": "i"}})
    return {"status": "success"} if result.deleted_count > 0 else {"status": "failed"}

def check_inventory_levels():
    """Verifica los niveles de inventario y devuelve los artículos con bajo stock."""
    low_stock_items = list(inventory_collection.find({"$expr": {"$lte": ["$quantity", "$threshold"]}}))
    return low_stock_items

# Funciones para manejar registros financieros
def record_transaction(amount, transaction_type, description):
    """Registra una transacción financiera."""
    transaction = {
        "amount": amount,
        "type": transaction_type,  # 'income' o 'expense'
        "description": description,
        "date": datetime.now()
    }
    result = financials_collection.insert_one(transaction)
    return str(result.inserted_id) if result.acknowledged else None

def generate_financial_report(start_date, end_date):
    """Genera un reporte financiero entre dos fechas."""
    # Convierte las fechas de string ISO8601 a objetos datetime
    start_date = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
    end_date = datetime.fromisoformat(end_date.replace("Z", "+00:00"))

    pipeline = [
        {"$match": {"date": {"$gte": start_date, "$lte": end_date}}},
        {"$group": {
            "_id": "$type",
            "total": {"$sum": "$amount"}
        }}
    ]

    results = list(financials_collection.aggregate(pipeline))
    report = {result['_id']: result['total'] for result in results}
    return report

# Funciones para generar indicadores clave de rendimiento (KPIs)
def calculate_occupancy_rate(start_date, end_date):
    """Calcula la tasa de ocupación de los consultorios en un rango de fechas."""
    total_slots = get_total_available_slots(start_date, end_date)
    booked_slots = appointments_collection.count_documents({
        "appointment_datetime": {"$gte": start_date, "$lte": end_date},
        "status": "scheduled"
    })
    occupancy_rate = (booked_slots / total_slots) * 100 if total_slots > 0 else 0
    return occupancy_rate

def get_total_available_slots(start_date, end_date):
    """Calcula el total de espacios disponibles para citas en un rango de fechas."""
    # Suponiendo que cada doctor trabaja 8 horas al día, con citas de 1 hora
    total_hours = 8
    slot_duration = 1  # Duración de cada cita en horas
    num_doctors = staff_collection.count_documents({"role": "Doctor"})
    num_days = (end_date - start_date).days + 1
    total_slots = total_hours / slot_duration * num_doctors * num_days
    return total_slots

def get_most_common_treatments():
    """Obtiene los tratamientos más comunes realizados."""
    pipeline = [
        {"$group": {
            "_id": "$reason",
            "count": {"$sum": 1}
        }},
        {"$sort": {"count": -1}},
        {"$limit": 5}
    ]
    results = list(appointments_collection.aggregate(pipeline))
    return results

# Función para enviar recordatorios de citas
async def send_appointment_reminders():
    """Envía recordatorios de citas programadas para el siguiente día."""
    tomorrow = datetime.now() + timedelta(days=1)
    start_of_day = datetime.combine(tomorrow.date(), datetime.min.time())
    end_of_day = datetime.combine(tomorrow.date(), datetime.max.time())

    appointments = appointments_collection.find({
        "appointment_datetime": {"$gte": start_of_day, "$lte": end_of_day},
        "status": "scheduled"
    })

    for appointment in appointments:
        patient = patients_collection.find_one({"_id": appointment["patient_id"]})
        if patient:
            message = f"Hola {patient['name']}, te recordamos tu cita mañana a las {appointment['appointment_datetime'].strftime('%H:%M')}."
            await schedule_whatsapp_message(patient['contact_info']['phone'], message)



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
    - Crea la colección 'payments' si no existe.
    - Guarda el registro con el número, nombre, correo, monto, método, y URL pública de la imagen.
    - Añade un timestamp, identificador único, y metadata de palabras clave.
    """
    # Asegurar que la colección `payments` existe
    if "payments" not in db.list_collection_names():
        db.create_collection("payments")

    # Crear un identificador único para el pago
    payment_id = str(uuid.uuid4())

    # Preparar metadata para el pago, incluyendo palabras clave
    keywords = ["pago", "factura", "recibo", "transacción", "servicio"]
    metadata = {
        "keywords": keywords,
        "description": "Registro de pago con comprobante y método especificado."
    }

    # Obtener información del usuario de alguna fuente (aquí, se asume que se puede acceder a través de to_number)
    # Ejemplo de estructura de usuario:
    user_info = {
        "phone_number": to_number,
        "name": "Nombre Usuario",  # Reemplaza según corresponda
        "email": "correo@ejemplo.com"  # Reemplaza según corresponda
    }

    # Construir el documento del pago
    payment_record = {
        "payment_id": payment_id,
        "user_info": user_info,
        "amount": amount,
        "payment_method": payment_method,
        "status": "pendiente",
        "created_at": datetime.now(),
        "media_url": media_url,
        "metadata": metadata,
        "additional_info": additional_info or {}
    }

    # Insertar el registro en la colección de pagos
    result = payments_collection.insert_one(payment_record)
    
    return {"success": True, "payment_id": payment_id} if result.acknowledged else {"success": False, "error": "Error al guardar el pago"}


    #------------------------Feedback

    # Crear conocimiento
def create_feedback(title, content, tags=None, metadata=None):
    """
    Crear un nuevo feedback en la colección `feedback`.

    :param title: Título del conocimiento
    :param content: Contenido principal del conocimiento
    :param tags: Lista de etiquetas o categorías (opcional)
    :param metadata: Diccionario con información adicional (opcional)
    :return: ID del conocimiento creado
    """
    feedback = {
        "title": title,
        "content": content,
        "tags": tags or [],
        "metadata": metadata or {},
        "created_at": datetime.now(),
        "updated_at": datetime.now(),
    }
    result = feedback_collection.insert_one(feedback)
    return str(result.inserted_id) if result.acknowledged else None
#-----------------------------Cruceros



def guardar_datos(nombre_crucero, compania_crucero, fecha_llegada, fecha_partida, numero_pasajeros, categoria_tour, tipo_tour, idioma_guia, ubicacion_llegada, requerimientos_especiales):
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
    data = {
        "nombre_crucero": nombre_crucero,
        "compania_crucero": compania_crucero,
        "fecha_llegada": fecha_llegada,
        "fecha_partida": fecha_partida,
        "numero_pasajeros": numero_pasajeros,
        "categoria_tour": categoria_tour,
        "tipo_tour": tipo_tour,
        "idioma_guia": idioma_guia,
        "ubicacion_llegada": ubicacion_llegada,
        "requerimientos_especiales": requerimientos_especiales,
        "created_at": datetime.now(),
        "updated_at": datetime.now()
    }

    result = tours_collection.insert_one(data)
    return str(result.inserted_id) if result.acknowledged else None
