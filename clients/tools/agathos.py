"""
Herramientas para Agathos Creative House - Agencia de contenido para redes sociales.

Campos que recopila:
- cliente: Nombre del negocio
- tipo: Servicio, Producto, Personal, Inmobiliaria
- background: Descripción del negocio
- recurrencia: Frecuencia de publicación
- notas: Notas adicionales
- personas: Número de personas (solo para tipo Personal)
"""
import os
import logging
from datetime import datetime
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

# Scopes para Google Sheets
SCOPES = ['https://www.googleapis.com/auth/spreadsheets']


def get_sheets_service():
    """Obtiene el servicio de Google Sheets autenticado."""
    try:
        credentials_file = os.getenv('GOOGLE_CREDENTIALS_FILE', 'credentials.json')
        if not os.path.exists(credentials_file):
            logger.error(f"Archivo de credenciales no encontrado: {credentials_file}")
            return None
        credentials = Credentials.from_service_account_file(credentials_file, scopes=SCOPES)
        return build('sheets', 'v4', credentials=credentials)
    except Exception as e:
        logger.error(f"Error al autenticar con Google Sheets: {e}")
        return None


# ============================================================
# FUNCIONES DE GUARDADO
# ============================================================

def save_client_info(
    cliente: str,
    tipo: str,
    background: str,
    recurrencia: int = 3,
    notas: str = "",
    personas: int = None,
    whatsapp: str = "",
    sheets_id: str = None
):
    """
    Guarda la información del cliente interesado en contenido para redes sociales.
    """
    try:
        service = get_sheets_service()
        if not service:
            return {"success": False, "message": "No se pudo autenticar con Google Sheets"}

        if not sheets_id:
            return {"success": False, "message": "No se configuró el sheets_id para este cliente"}

        fecha_inicio = datetime.now().strftime("%Y-%m-%d")
        values = [[
            cliente,
            tipo,
            fecha_inicio,
            recurrencia,
            notas,
            background,
            personas if personas else "",
            whatsapp,
            "Activo"
        ]]

        body = {'values': values}
        result = service.spreadsheets().values().append(
            spreadsheetId=sheets_id,
            range='Clientes!A:I',
            valueInputOption='RAW',
            insertDataOption='INSERT_ROWS',
            body=body
        ).execute()

        logger.info(f"Cliente guardado: {cliente}")
        return {
            "success": True,
            "message": f"Cliente guardado exitosamente. Un representante te contactará pronto con un post de muestra personalizado."
        }

    except Exception as e:
        logger.error(f"Error al guardar cliente: {e}")
        return {"success": False, "message": f"Error: {e}"}


def save_media(
    cliente: str,
    media_url: str,
    media_type: str,
    sheets_id: str = None
):
    """
    Registra una imagen (logo o producto) enviada por el cliente.
    """
    try:
        service = get_sheets_service()
        if not service:
            return {"success": False, "message": "No se pudo autenticar con Google Sheets"}

        if not sheets_id:
            return {"success": False, "message": "No se configuró el sheets_id"}

        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        values = [[cliente, media_type, media_url, fecha]]
        body = {'values': values}

        service.spreadsheets().values().append(
            spreadsheetId=sheets_id,
            range='ClienteMedia!A:D',
            valueInputOption='RAW',
            insertDataOption='INSERT_ROWS',
            body=body
        ).execute()

        logger.info(f"Media registrado: {cliente} - {media_type}")
        return {
            "success": True,
            "message": f"{'Logo' if media_type == 'logo' else 'Foto de producto'} guardado exitosamente."
        }

    except Exception as e:
        logger.error(f"Error guardando media: {e}")
        return {"success": False, "message": f"Error: {e}"}


# ============================================================
# DEFINICIÓN DE HERRAMIENTAS PARA OPENAI
# ============================================================

TOOLS = [
    {
        "name": "save_client_info",
        "type": "function",
        "description": "Guarda la información del cliente interesado en contenido para redes sociales. NO necesitas pedir el WhatsApp, el sistema lo obtiene automáticamente.",
        "parameters": {
            "type": "object",
            "properties": {
                "cliente": {
                    "type": "string",
                    "description": "Nombre del negocio o marca"
                },
                "tipo": {
                    "type": "string",
                    "enum": ["Servicio", "Producto", "Personal", "Inmobiliaria"],
                    "description": "Tipo de negocio del cliente"
                },
                "recurrencia": {
                    "type": "integer",
                    "description": "Frecuencia de publicación: 1=Diario, 2=Cada 2 días, 3=Cada 3 días, 7=Semanal",
                    "minimum": 1,
                    "maximum": 30
                },
                "notas": {
                    "type": "string",
                    "description": "Notas especiales que el cliente mencionó"
                },
                "background": {
                    "type": "string",
                    "description": "Descripción del negocio: qué hacen, servicios/productos"
                },
                "personas": {
                    "type": "integer",
                    "description": "Número de personas (solo para tipo Personal)",
                    "minimum": 1
                }
            },
            "required": ["cliente", "tipo", "background"],
            "additionalProperties": False
        }
    },
    {
        "name": "save_media",
        "type": "function",
        "description": "Guarda una imagen (logo o foto de producto) enviada por el cliente.",
        "parameters": {
            "type": "object",
            "properties": {
                "cliente": {
                    "type": "string",
                    "description": "Nombre del negocio o marca"
                },
                "media_url": {
                    "type": "string",
                    "description": "URL de la imagen que el cliente envió"
                },
                "media_type": {
                    "type": "string",
                    "enum": ["logo", "producto"],
                    "description": "Tipo de imagen"
                }
            },
            "required": ["cliente", "media_url", "media_type"],
            "additionalProperties": False
        }
    }
]


# ============================================================
# MAPEO DE FUNCIONES
# ============================================================

FUNCTION_MAP = {
    "save_client_info": save_client_info,
    "save_media": save_media,
}
