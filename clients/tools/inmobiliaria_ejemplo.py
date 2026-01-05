"""
Herramientas para Inmobiliaria - Ejemplo de captura de leads inmobiliarios.

Campos que recopila:
- nombre: Nombre del interesado
- tipo_operacion: Compra, Venta, Renta
- tipo_propiedad: Casa, Departamento, Terreno, Local, Oficina
- zona: Zona o colonia de interés
- presupuesto_min: Presupuesto mínimo
- presupuesto_max: Presupuesto máximo
- habitaciones: Número de habitaciones (para casas/deptos)
- notas: Características especiales que busca
"""
import os
import logging
from datetime import datetime
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)

SCOPES = ['https://www.googleapis.com/auth/spreadsheets']


def get_sheets_service():
    """Obtiene el servicio de Google Sheets autenticado."""
    try:
        credentials_file = os.getenv('GOOGLE_CREDENTIALS_FILE', 'credentials.json')
        if not os.path.exists(credentials_file):
            return None
        credentials = Credentials.from_service_account_file(credentials_file, scopes=SCOPES)
        return build('sheets', 'v4', credentials=credentials)
    except Exception as e:
        logger.error(f"Error autenticando: {e}")
        return None


# ============================================================
# FUNCIONES DE GUARDADO
# ============================================================

def guardar_lead_inmobiliario(
    nombre: str,
    tipo_operacion: str,
    tipo_propiedad: str,
    zona: str = "",
    presupuesto_min: float = None,
    presupuesto_max: float = None,
    habitaciones: int = None,
    notas: str = "",
    whatsapp: str = "",
    sheets_id: str = None
):
    """
    Guarda un lead de persona interesada en comprar/rentar/vender propiedad.
    """
    try:
        service = get_sheets_service()
        if not service:
            return {"success": False, "message": "No se pudo autenticar con Google Sheets"}

        if not sheets_id:
            return {"success": False, "message": "No se configuró el sheets_id"}

        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Formatear presupuesto
        presupuesto = ""
        if presupuesto_min and presupuesto_max:
            presupuesto = f"${presupuesto_min:,.0f} - ${presupuesto_max:,.0f}"
        elif presupuesto_max:
            presupuesto = f"Hasta ${presupuesto_max:,.0f}"
        elif presupuesto_min:
            presupuesto = f"Desde ${presupuesto_min:,.0f}"

        values = [[
            fecha,
            nombre,
            whatsapp,
            tipo_operacion,
            tipo_propiedad,
            zona,
            presupuesto,
            habitaciones if habitaciones else "",
            notas,
            "Nuevo"  # Estado
        ]]

        body = {'values': values}
        service.spreadsheets().values().append(
            spreadsheetId=sheets_id,
            range='Leads!A:J',
            valueInputOption='RAW',
            insertDataOption='INSERT_ROWS',
            body=body
        ).execute()

        logger.info(f"Lead inmobiliario guardado: {nombre}")
        return {
            "success": True,
            "message": "He registrado tu información. Un asesor inmobiliario te contactará pronto con opciones que se ajusten a lo que buscas."
        }

    except Exception as e:
        logger.error(f"Error guardando lead: {e}")
        return {"success": False, "message": f"Error: {e}"}


def agendar_visita(
    nombre: str,
    propiedad_id: str,
    fecha_preferida: str,
    horario_preferido: str = "",
    notas: str = "",
    whatsapp: str = "",
    sheets_id: str = None
):
    """
    Agenda una visita a una propiedad.
    """
    try:
        service = get_sheets_service()
        if not service:
            return {"success": False, "message": "No se pudo autenticar"}

        if not sheets_id:
            return {"success": False, "message": "No se configuró el sheets_id"}

        fecha_registro = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        values = [[
            fecha_registro,
            nombre,
            whatsapp,
            propiedad_id,
            fecha_preferida,
            horario_preferido,
            notas,
            "Pendiente"
        ]]

        body = {'values': values}
        service.spreadsheets().values().append(
            spreadsheetId=sheets_id,
            range='Visitas!A:H',
            valueInputOption='RAW',
            insertDataOption='INSERT_ROWS',
            body=body
        ).execute()

        return {
            "success": True,
            "message": f"He agendado tu visita para {fecha_preferida}. Te confirmaremos la hora exacta por WhatsApp."
        }

    except Exception as e:
        logger.error(f"Error agendando visita: {e}")
        return {"success": False, "message": f"Error: {e}"}


# ============================================================
# DEFINICIÓN DE HERRAMIENTAS PARA OPENAI
# ============================================================

TOOLS = [
    {
        "name": "guardar_lead_inmobiliario",
        "type": "function",
        "description": "Guarda información de una persona interesada en comprar, rentar o vender una propiedad. NO pidas el WhatsApp, se obtiene automáticamente.",
        "parameters": {
            "type": "object",
            "properties": {
                "nombre": {
                    "type": "string",
                    "description": "Nombre de la persona interesada"
                },
                "tipo_operacion": {
                    "type": "string",
                    "enum": ["Compra", "Renta", "Venta"],
                    "description": "Qué quiere hacer: comprar, rentar o vender"
                },
                "tipo_propiedad": {
                    "type": "string",
                    "enum": ["Casa", "Departamento", "Terreno", "Local comercial", "Oficina", "Bodega"],
                    "description": "Tipo de propiedad que busca"
                },
                "zona": {
                    "type": "string",
                    "description": "Zona, colonia o ciudad de interés"
                },
                "presupuesto_min": {
                    "type": "number",
                    "description": "Presupuesto mínimo en pesos"
                },
                "presupuesto_max": {
                    "type": "number",
                    "description": "Presupuesto máximo en pesos"
                },
                "habitaciones": {
                    "type": "integer",
                    "description": "Número de habitaciones que busca",
                    "minimum": 1
                },
                "notas": {
                    "type": "string",
                    "description": "Características especiales: estacionamiento, jardín, amenidades, etc."
                }
            },
            "required": ["nombre", "tipo_operacion", "tipo_propiedad"],
            "additionalProperties": False
        }
    },
    {
        "name": "agendar_visita",
        "type": "function",
        "description": "Agenda una visita a una propiedad específica.",
        "parameters": {
            "type": "object",
            "properties": {
                "nombre": {
                    "type": "string",
                    "description": "Nombre de la persona"
                },
                "propiedad_id": {
                    "type": "string",
                    "description": "ID o descripción de la propiedad a visitar"
                },
                "fecha_preferida": {
                    "type": "string",
                    "description": "Fecha preferida para la visita (ej: 'lunes', '15 de enero', 'esta semana')"
                },
                "horario_preferido": {
                    "type": "string",
                    "description": "Horario preferido (ej: 'mañana', 'tarde', '10am')"
                },
                "notas": {
                    "type": "string",
                    "description": "Notas adicionales para la visita"
                }
            },
            "required": ["nombre", "propiedad_id", "fecha_preferida"],
            "additionalProperties": False
        }
    }
]


# ============================================================
# MAPEO DE FUNCIONES
# ============================================================

FUNCTION_MAP = {
    "guardar_lead_inmobiliario": guardar_lead_inmobiliario,
    "agendar_visita": agendar_visita,
}
