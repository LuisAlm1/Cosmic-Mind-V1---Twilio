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

# Scopes para Google Sheets y Drive API
SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]

# ID de la carpeta raíz en Google Drive para clientes (configurar en .env)
DRIVE_CLIENTS_FOLDER_ID = os.getenv('GOOGLE_DRIVE_CLIENTS_FOLDER_ID', '')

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


def get_drive_service():
    """Obtiene el servicio de Google Drive autenticado."""
    try:
        credentials_file = os.getenv('GOOGLE_CREDENTIALS_FILE', 'credentials.json')

        if not os.path.exists(credentials_file):
            logger.error(f"Archivo de credenciales no encontrado: {credentials_file}")
            return None

        credentials = Credentials.from_service_account_file(
            credentials_file, scopes=SCOPES
        )
        service = build('drive', 'v3', credentials=credentials)
        return service
    except Exception as e:
        logger.error(f"Error al autenticar con Google Drive: {e}")
        return None


def get_or_create_drive_folder(drive_service, folder_name, parent_folder_id=None):
    """
    Busca una carpeta por nombre en Drive, o la crea si no existe.

    Args:
        drive_service: Servicio de Google Drive autenticado
        folder_name: Nombre de la carpeta a buscar/crear
        parent_folder_id: ID de la carpeta padre (opcional)

    Returns:
        str: ID de la carpeta encontrada o creada
    """
    try:
        # Buscar carpeta existente
        query = f"name='{folder_name}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        if parent_folder_id:
            query += f" and '{parent_folder_id}' in parents"

        results = drive_service.files().list(
            q=query,
            spaces='drive',
            fields='files(id, name)'
        ).execute()

        files = results.get('files', [])

        if files:
            logger.info(f"Carpeta '{folder_name}' encontrada: {files[0]['id']}")
            return files[0]['id']

        # Crear carpeta si no existe
        file_metadata = {
            'name': folder_name,
            'mimeType': 'application/vnd.google-apps.folder'
        }
        if parent_folder_id:
            file_metadata['parents'] = [parent_folder_id]

        folder = drive_service.files().create(
            body=file_metadata,
            fields='id'
        ).execute()

        logger.info(f"Carpeta '{folder_name}' creada: {folder['id']}")
        return folder['id']

    except Exception as e:
        logger.error(f"Error al buscar/crear carpeta '{folder_name}': {e}")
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


def save_client_media(
    cliente: str,
    media_url: str,
    media_type: str
):
    """
    Guarda una imagen (logo o foto de producto) en Google Drive en la carpeta del cliente.

    Args:
        cliente: Nombre del negocio (se usará para crear la carpeta)
        media_url: URL de la imagen a descargar
        media_type: "logo" o "producto"

    Returns:
        dict: {"success": bool, "message": str, "drive_link": str}
    """
    import requests
    import tempfile
    import io
    from googleapiclient.http import MediaFileUpload, MediaIoBaseUpload

    try:
        # Obtener servicio de Drive
        drive_service = get_drive_service()
        if not drive_service:
            return {"success": False, "message": "No se pudo autenticar con Google Drive"}

        # Verificar que tenemos la carpeta raíz configurada
        if not DRIVE_CLIENTS_FOLDER_ID:
            logger.error("GOOGLE_DRIVE_CLIENTS_FOLDER_ID no está configurado en .env")
            return {"success": False, "message": "Carpeta de clientes en Drive no configurada"}

        # Crear/obtener carpeta del cliente
        client_folder_id = get_or_create_drive_folder(
            drive_service,
            cliente,
            DRIVE_CLIENTS_FOLDER_ID
        )
        if not client_folder_id:
            return {"success": False, "message": f"No se pudo crear carpeta para {cliente}"}

        # Crear/obtener subcarpeta (logos o productos)
        subfolder_name = "Logos" if media_type == "logo" else "Productos"
        subfolder_id = get_or_create_drive_folder(
            drive_service,
            subfolder_name,
            client_folder_id
        )
        if not subfolder_id:
            return {"success": False, "message": f"No se pudo crear subcarpeta {subfolder_name}"}

        # Descargar la imagen
        logger.info(f"Descargando imagen desde: {media_url}")
        response = requests.get(media_url, timeout=30)
        if response.status_code != 200:
            logger.error(f"Error al descargar media: HTTP {response.status_code}")
            return {"success": False, "message": f"No se pudo descargar la imagen (HTTP {response.status_code})"}

        # Determinar tipo MIME y extensión
        content_type = response.headers.get('Content-Type', 'image/jpeg')
        ext = "jpg"
        if "png" in content_type:
            ext = "png"
        elif "gif" in content_type:
            ext = "gif"
        elif "webp" in content_type:
            ext = "webp"

        # Generar nombre de archivo
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{media_type}_{timestamp}.{ext}"

        # Subir a Google Drive
        file_metadata = {
            'name': filename,
            'parents': [subfolder_id]
        }

        media = MediaIoBaseUpload(
            io.BytesIO(response.content),
            mimetype=content_type,
            resumable=True
        )

        file = drive_service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id, webViewLink'
        ).execute()

        drive_link = file.get('webViewLink', '')
        logger.info(f"Media guardado en Google Drive para {cliente}: {drive_link}")

        return {
            "success": True,
            "message": f"{'Logo' if media_type == 'logo' else 'Foto de producto'} guardado exitosamente en Google Drive.",
            "drive_link": drive_link
        }

    except Exception as e:
        logger.error(f"Error guardando media del cliente en Drive: {e}")
        return {"success": False, "message": f"Error al guardar en Drive: {e}"}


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
