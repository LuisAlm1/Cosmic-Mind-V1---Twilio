"""
Módulo para cargar y manejar configuración de múltiples clientes.

Cada cliente tiene:
- name: Nombre del cliente
- twilio_number: Número de Twilio para enviar mensajes
- twilio_account: "shared" para usar cuenta principal, o dict con {sid, token}
- sheets_id: ID del Google Sheet donde guardar leads
- prompt_file: Ruta al archivo con el system prompt
"""
import os
import json
import logging
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Ruta base del proyecto
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CLIENTS_DIR = os.path.join(BASE_DIR, "clients")
CONFIG_FILE = os.path.join(CLIENTS_DIR, "config.json")


@dataclass
class ClientConfig:
    """Configuración de un cliente."""
    client_id: str
    name: str
    twilio_number: str
    twilio_sid: str
    twilio_token: str
    sheets_id: str
    system_prompt: str

    def uses_shared_twilio(self) -> bool:
        """Retorna True si usa la cuenta de Twilio compartida."""
        return self.twilio_sid == os.getenv('TWILIO_ACCOUNT_SID')


# Cache de configuración
_clients_cache: dict[str, ClientConfig] = {}
_cache_loaded = False


def _load_prompt(prompt_file: str) -> str:
    """Carga el system prompt desde un archivo."""
    prompt_path = os.path.join(CLIENTS_DIR, prompt_file)

    if not os.path.exists(prompt_path):
        logger.error(f"Archivo de prompt no encontrado: {prompt_path}")
        return ""

    with open(prompt_path, 'r', encoding='utf-8') as f:
        return f.read().strip()


def _load_clients():
    """Carga la configuración de todos los clientes desde config.json."""
    global _clients_cache, _cache_loaded

    if not os.path.exists(CONFIG_FILE):
        logger.error(f"Archivo de configuración no encontrado: {CONFIG_FILE}")
        return

    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)

        # Credenciales compartidas de Twilio (del .env)
        shared_twilio_sid = os.getenv('TWILIO_ACCOUNT_SID', '')
        shared_twilio_token = os.getenv('TWILIO_AUTH_TOKEN', '')

        for client_id, client_data in config.items():
            # Determinar credenciales de Twilio
            twilio_account = client_data.get('twilio_account', 'shared')

            if twilio_account == 'shared':
                twilio_sid = shared_twilio_sid
                twilio_token = shared_twilio_token
            else:
                # Cliente con su propia cuenta de Twilio
                twilio_sid = twilio_account.get('sid', '')
                twilio_token = twilio_account.get('token', '')

            # Cargar system prompt
            prompt_file = client_data.get('prompt_file', '')
            system_prompt = _load_prompt(prompt_file) if prompt_file else ''

            _clients_cache[client_id] = ClientConfig(
                client_id=client_id,
                name=client_data.get('name', client_id),
                twilio_number=client_data.get('twilio_number', ''),
                twilio_sid=twilio_sid,
                twilio_token=twilio_token,
                sheets_id=client_data.get('sheets_id', ''),
                system_prompt=system_prompt
            )

            logger.info(f"Cliente cargado: {client_id} ({client_data.get('name')})")

        _cache_loaded = True
        logger.info(f"Total de clientes cargados: {len(_clients_cache)}")

    except json.JSONDecodeError as e:
        logger.error(f"Error al parsear config.json: {e}")
    except Exception as e:
        logger.error(f"Error al cargar configuración de clientes: {e}")


def get_client(client_id: str) -> Optional[ClientConfig]:
    """
    Obtiene la configuración de un cliente por su ID.

    Args:
        client_id: Identificador único del cliente (ej: "agathos", "inmobiliaria-xyz")

    Returns:
        ClientConfig o None si no se encuentra
    """
    global _cache_loaded

    if not _cache_loaded:
        _load_clients()

    return _clients_cache.get(client_id)


def reload_clients():
    """Recarga la configuración de clientes (útil después de modificar config.json)."""
    global _clients_cache, _cache_loaded
    _clients_cache = {}
    _cache_loaded = False
    _load_clients()


def list_clients() -> list[str]:
    """Retorna lista de IDs de clientes configurados."""
    global _cache_loaded

    if not _cache_loaded:
        _load_clients()

    return list(_clients_cache.keys())
