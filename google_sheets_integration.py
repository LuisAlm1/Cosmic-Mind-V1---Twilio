"""
Integración con Google Sheets para guardar datos de clientes potenciales
"""
import os
import logging
from datetime import datetime
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

# Scopes para Google Sheets API
SCOPES = ['https://www.googleapis.com/auth/spreadsheets']

# ID de la hoja de cálculo (se obtiene de la URL)
# https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit
SPREADSHEET_ID = os.getenv('GOOGLE_SHEETS_ID')

# Nombre de las hojas
LEADS_SHEET = 'Leads'
CLIENTES_SHEET = 'Clientes'


def get_sheets_service():
    """Obtiene el servicio de Google Sheets autenticado."""
    try:
        credentials_file = os.getenv('GOOGLE_CREDENTIALS_FILE', 'credentials.json')

        if not os.path.exists(credentials_file):
            logger.error(f"Archivo de credenciales no encontrado: {credentials_file}")
            return None

        credentials = Credentials.from_service_account_file(
            credentials_file, scopes=SCOPES
        )
        service = build('sheets', 'v4', credentials=credentials)
        return service
    except Exception as e:
        logger.error(f"Error al autenticar con Google Sheets: {e}")
        return None


def save_lead_to_sheets(whatsapp: str, nombre_negocio: str = "", notas: str = ""):
    """
    Guarda un lead (contacto interesado) en Google Sheets.

    Args:
        whatsapp: Número de WhatsApp del lead
        nombre_negocio: Nombre del negocio (si se proporcionó)
        notas: Notas adicionales de la conversación

    Returns:
        dict: {"success": bool, "message": str}
    """
    try:
        service = get_sheets_service()
        if not service:
            return {"success": False, "message": "No se pudo autenticar con Google Sheets"}

        # Preparar datos
        fecha_actual = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        values = [[
            fecha_actual,
            whatsapp,
            nombre_negocio,
            notas,
            "Pendiente contacto"  # Estado inicial
        ]]

        # Insertar en la hoja de Leads
        body = {'values': values}
        result = service.spreadsheets().values().append(
            spreadsheetId=SPREADSHEET_ID,
            range=f'{LEADS_SHEET}!A:E',
            valueInputOption='RAW',
            insertDataOption='INSERT_ROWS',
            body=body
        ).execute()

        logger.info(f"Lead guardado en Google Sheets: {whatsapp}")
        return {
            "success": True,
            "message": f"Lead guardado exitosamente. {result.get('updates', {}).get('updatedCells', 0)} celdas actualizadas."
        }

    except HttpError as error:
        logger.error(f"Error HTTP al guardar lead: {error}")
        return {"success": False, "message": f"Error al guardar en Google Sheets: {error}"}
    except Exception as e:
        logger.error(f"Error al guardar lead: {e}")
        return {"success": False, "message": f"Error inesperado: {e}"}


def save_client_info_to_sheets(
    cliente: str,
    tipo: str,
    background: str,
    recurrencia: int = 3,
    notas: str = "",
    personas: int = None,
    whatsapp: str = ""
):
    """
    Guarda la información completa del cliente en Google Sheets.

    Args:
        cliente: Nombre del negocio
        tipo: Servicio, Producto, Personal, Inmobiliaria
        background: Información del negocio
        recurrencia: 1=Diario, 2=Cada 2 días, etc. (default: 3)
        notas: Notas a considerar para generar contenido
        personas: Número de personas (para tipo Personal)
        whatsapp: Número de WhatsApp del cliente

    Returns:
        dict: {"success": bool, "message": str}
    """
    try:
        service = get_sheets_service()
        if not service:
            return {"success": False, "message": "No se pudo autenticar con Google Sheets"}

        # Preparar datos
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
            "Activo"  # Estado
        ]]

        # Insertar en la hoja de Clientes
        body = {'values': values}
        result = service.spreadsheets().values().append(
            spreadsheetId=SPREADSHEET_ID,
            range=f'{CLIENTES_SHEET}!A:I',
            valueInputOption='RAW',
            insertDataOption='INSERT_ROWS',
            body=body
        ).execute()

        logger.info(f"Cliente guardado en Google Sheets: {cliente}")

        return {
            "success": True,
            "message": f"Cliente guardado exitosamente. {result.get('updates', {}).get('updatedCells', 0)} celdas actualizadas. Un representante lo contactará pronto con un post de muestra personalizado."
        }

    except HttpError as error:
        logger.error(f"Error HTTP al guardar cliente: {error}")
        return {"success": False, "message": f"Error al guardar en Google Sheets: {error}"}
    except Exception as e:
        logger.error(f"Error al guardar cliente: {e}")
        return {"success": False, "message": f"Error inesperado: {e}"}


# Directorio base para guardar archivos de clientes
CLIENT_MEDIA_DIR = "/var/www/agathoscreative/clientes"


def save_client_media(
    cliente: str,
    media_url: str,
    media_type: str
):
    """
    Guarda una imagen (logo o foto de producto) en la carpeta del cliente.

    Args:
        cliente: Nombre del negocio (se usará para crear la carpeta)
        media_url: URL de la imagen a descargar
        media_type: "logo" o "producto"

    Returns:
        dict: {"success": bool, "message": str, "saved_path": str}
    """
    import aiohttp
    import asyncio
    import re
    import unicodedata
    from datetime import datetime

    def sanitize_folder_name(name):
        """Sanitiza el nombre para usarlo como carpeta."""
        # Normalizar unicode y eliminar acentos
        name = unicodedata.normalize('NFKD', name)
        name = ''.join(c for c in name if unicodedata.category(c) != 'Mn')
        # Reemplazar espacios y caracteres especiales
        name = re.sub(r'[^\w\s-]', '', name)
        name = re.sub(r'[\s]+', '_', name)
        return name.strip('_')

    try:
        # Crear nombre de carpeta sanitizado
        folder_name = sanitize_folder_name(cliente)
        client_folder = os.path.join(CLIENT_MEDIA_DIR, folder_name)

        # Crear carpeta del cliente si no existe
        os.makedirs(client_folder, exist_ok=True)
        logger.info(f"Carpeta del cliente creada/verificada: {client_folder}")

        # Determinar subcarpeta según tipo
        if media_type == "logo":
            subfolder = os.path.join(client_folder, "logos")
        else:
            subfolder = os.path.join(client_folder, "productos")

        os.makedirs(subfolder, exist_ok=True)

        # Generar nombre de archivo único
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Extraer extensión de la URL o usar jpg por defecto
        ext = "jpg"
        if ".png" in media_url.lower():
            ext = "png"
        elif ".jpeg" in media_url.lower():
            ext = "jpeg"
        elif ".gif" in media_url.lower():
            ext = "gif"
        elif ".webp" in media_url.lower():
            ext = "webp"

        filename = f"{media_type}_{timestamp}.{ext}"
        file_path = os.path.join(subfolder, filename)

        # Descargar la imagen
        import requests
        response = requests.get(media_url, timeout=30)
        if response.status_code == 200:
            with open(file_path, 'wb') as f:
                f.write(response.content)

            logger.info(f"Media guardado para {cliente}: {file_path}")
            return {
                "success": True,
                "message": f"{'Logo' if media_type == 'logo' else 'Foto de producto'} guardado exitosamente.",
                "saved_path": file_path
            }
        else:
            logger.error(f"Error al descargar media: HTTP {response.status_code}")
            return {
                "success": False,
                "message": f"No se pudo descargar la imagen (HTTP {response.status_code})"
            }

    except Exception as e:
        logger.error(f"Error guardando media del cliente: {e}")
        return {"success": False, "message": f"Error al guardar: {e}"}


def init_google_sheets():
    """
    Inicializa las hojas de Google Sheets con los encabezados si no existen.

    Returns:
        dict: {"success": bool, "message": str}
    """
    try:
        service = get_sheets_service()
        if not service:
            return {"success": False, "message": "No se pudo autenticar con Google Sheets"}

        # Encabezados para la hoja de Leads
        leads_headers = [["Fecha", "WhatsApp", "Nombre Negocio", "Notas", "Estado"]]

        # Encabezados para la hoja de Clientes
        clientes_headers = [[
            "Cliente", "Tipo", "Fecha de inicio", "Recurrencia",
            "Notas a considerar", "Background", "Personas", "WhatsApp", "Estado"
        ]]

        messages = []

        # Verificar e inicializar hoja de Leads
        try:
            service.spreadsheets().values().get(
                spreadsheetId=SPREADSHEET_ID,
                range=f'{LEADS_SHEET}!A1:E1'
            ).execute()
            messages.append(f"Hoja {LEADS_SHEET} ya existe")
        except:
            # Crear encabezados si no existen
            body = {'values': leads_headers}
            service.spreadsheets().values().update(
                spreadsheetId=SPREADSHEET_ID,
                range=f'{LEADS_SHEET}!A1:E1',
                valueInputOption='RAW',
                body=body
            ).execute()
            messages.append(f"Hoja {LEADS_SHEET} inicializada")

        # Verificar e inicializar hoja de Clientes
        try:
            service.spreadsheets().values().get(
                spreadsheetId=SPREADSHEET_ID,
                range=f'{CLIENTES_SHEET}!A1:I1'
            ).execute()
            messages.append(f"Hoja {CLIENTES_SHEET} ya existe")
        except:
            # Crear encabezados si no existen
            body = {'values': clientes_headers}
            service.spreadsheets().values().update(
                spreadsheetId=SPREADSHEET_ID,
                range=f'{CLIENTES_SHEET}!A1:I1',
                valueInputOption='RAW',
                body=body
            ).execute()
            messages.append(f"Hoja {CLIENTES_SHEET} inicializada")

        return {"success": True, "message": ". ".join(messages)}

    except Exception as e:
        logger.error(f"Error al inicializar Google Sheets: {e}")
        return {"success": False, "message": f"Error: {e}"}
