"""
Script para inicializar las hojas de Google Sheets
Ejecutar: python init_sheets.py
"""
import os
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
SPREADSHEET_ID = os.getenv('GOOGLE_SHEETS_ID')

def create_sheets():
    """Crea las hojas 'Leads' y 'Clientes' si no existen."""
    try:
        # Autenticar
        credentials_file = os.getenv('GOOGLE_CREDENTIALS_FILE', 'credentials.json')
        if not os.path.exists(credentials_file):
            print(f"❌ Error: No se encontró el archivo {credentials_file}")
            return False

        credentials = Credentials.from_service_account_file(credentials_file, scopes=SCOPES)
        service = build('sheets', 'v4', credentials=credentials)

        # Obtener las hojas existentes
        spreadsheet = service.spreadsheets().get(spreadsheetId=SPREADSHEET_ID).execute()
        existing_sheets = [sheet['properties']['title'] for sheet in spreadsheet.get('sheets', [])]

        print(f"📊 Hojas existentes: {existing_sheets}")

        # Crear las hojas necesarias si no existen
        requests = []

        if 'Leads' not in existing_sheets:
            requests.append({
                'addSheet': {
                    'properties': {
                        'title': 'Leads'
                    }
                }
            })
            print("➕ Creando hoja 'Leads'...")

        if 'Clientes' not in existing_sheets:
            requests.append({
                'addSheet': {
                    'properties': {
                        'title': 'Clientes'
                    }
                }
            })
            print("➕ Creando hoja 'Clientes'...")

        # Ejecutar las solicitudes de creación
        if requests:
            body = {'requests': requests}
            service.spreadsheets().batchUpdate(
                spreadsheetId=SPREADSHEET_ID,
                body=body
            ).execute()
            print("✅ Hojas creadas exitosamente")
        else:
            print("✅ Las hojas ya existen, no se necesita crear")

        # Agregar encabezados
        print("\n📝 Agregando encabezados...")

        # Encabezados para Leads
        leads_headers = [["Fecha", "WhatsApp", "Nombre Negocio", "Notas", "Estado"]]
        service.spreadsheets().values().update(
            spreadsheetId=SPREADSHEET_ID,
            range='Leads!A1:E1',
            valueInputOption='RAW',
            body={'values': leads_headers}
        ).execute()
        print("✅ Encabezados de 'Leads' agregados")

        # Encabezados para Clientes
        clientes_headers = [[
            "Cliente", "Tipo", "Fecha de inicio", "Recurrencia",
            "Notas a considerar", "Background", "Personas", "WhatsApp", "Estado"
        ]]
        service.spreadsheets().values().update(
            spreadsheetId=SPREADSHEET_ID,
            range='Clientes!A1:I1',
            valueInputOption='RAW',
            body={'values': clientes_headers}
        ).execute()
        print("✅ Encabezados de 'Clientes' agregados")

        print(f"\n🎉 ¡Listo! Tu Google Sheet está configurado correctamente")
        print(f"🔗 Ver en: https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit")
        return True

    except HttpError as error:
        print(f"❌ Error HTTP de Google Sheets: {error}")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    if not SPREADSHEET_ID:
        print("❌ Error: La variable GOOGLE_SHEETS_ID no está configurada")
        print("Agrégala a tu archivo .env")
    else:
        create_sheets()
