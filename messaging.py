# messaging.py
import os
import httpx
import logging
from dotenv import load_dotenv

load_dotenv()

TWILIO_ACCOUNT_SID = os.getenv('TWILIO_ACCOUNT_SID')
TWILIO_AUTH_TOKEN = os.getenv('TWILIO_AUTH_TOKEN')
TWILIO_PHONE_NUMBER = os.getenv('TWILIO_PHONE_NUMBER')

async def send_whatsapp_message(to: str, message: str):
    """
    Envía un mensaje de WhatsApp usando la API de Twilio.
    """
    try:
        async with httpx.AsyncClient() as async_client:
            response = await async_client.post(
                url=f'https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json',
                auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
                data={
                    'From': TWILIO_PHONE_NUMBER,
                    'To': f'whatsapp:{to}',
                    'Body': message,
                },
                timeout=10.0
            )
            response.raise_for_status()
            result = response.json()
            logging.info(f"Mensaje enviado, SID: {result['sid']}")
            return result
    except Exception as e:
        logging.error(f"Error al enviar mensaje: {str(e)}")
        return None
