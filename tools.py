# tools.py

import asyncio
from funciones import (
    # Funciones existentes
    send_mail,
    obtener_noticias,
    make_bland_call,
    list_images_in_public,
    send_multimedia,
    create_lead,
    update_lead,
    delete_lead,
    search_lead,
    list_multimedia_files,
    schedule_whatsapp_message,
    # Nuevas funciones para el consultorio dental
    create_patient,
    update_patient,
    delete_patient,
    create_appointment,
    update_appointment,
    delete_appointment,
    add_inventory_item,
    update_inventory_item,
    delete_inventory_item,
    check_inventory_levels,
    record_transaction,
    generate_financial_report,
    calculate_occupancy_rate,
    get_most_common_treatments,
    send_appointment_reminders,
    # Funciones para manejar doctores y personal
    create_staff_member,
    update_staff_member,
    delete_staff_member,
    find_staff_member_by_name,
    get_unique_doctor,
    get_unique_staff_member,
    generate_video,
    find_patient_by_name,
    # Agrega más funciones si las tienes
    # Función de generación de imágenes
    imaginar_una_escena,
    create_payment,
    create_feedback,
    guardar_datos,
)

from stocks import obtener_datos_ticker  # Nueva importación

# Importar funciones de Stripe
from stripe_integration import (
    create_payment_link,
    retrieve_payment_link,
    list_payments_by_metadata,
    create_payment_intent,
    retrieve_payment_intent,
    refund_payment,
    confirm_payment
)

from developer import (
    buscar_archivos_y_carpetas_async,
    leer_archivo_async,
    crear_archivo_o_carpeta_async
)

# Importar funciones de Google Sheets
from google_sheets_integration import (
    save_lead_to_sheets,
    save_client_info_to_sheets,
    save_client_media
)


# Mapear las funciones disponibles para el asistente
function_map = {
    # Funciones existentes
    "imaginar_una_escena": imaginar_una_escena,
    "create_payment": create_payment,
    "send_mail": send_mail,
    "obtener_noticias": obtener_noticias,
    "make_bland_call": make_bland_call,
    "send_multimedia": send_multimedia,
    "list_multimedia_files": list_multimedia_files,
    "list_images_in_public": list_images_in_public,
    "create_lead": create_lead,
    "update_lead": update_lead,
    "delete_lead": delete_lead,
    "search_lead": search_lead,
    "generate_video": generate_video,
    "schedule_whatsapp_message": schedule_whatsapp_message,
    # Nuevas funciones para el consultorio dental
    "create_patient": create_patient,
    "update_patient": update_patient,
    "delete_patient": delete_patient,
    "create_appointment": create_appointment,
    "update_appointment": update_appointment,
    "delete_appointment": delete_appointment,
    "add_inventory_item": add_inventory_item,
    "update_inventory_item": update_inventory_item,
    "delete_inventory_item": delete_inventory_item,
    "check_inventory_levels": check_inventory_levels,
    "record_transaction": record_transaction,
    "generate_financial_report": generate_financial_report,
    "calculate_occupancy_rate": calculate_occupancy_rate,
    "get_most_common_treatments": get_most_common_treatments,
    "send_appointment_reminders": send_appointment_reminders,
    # Funciones para manejar doctores y personal
    "create_staff_member": create_staff_member,
    "update_staff_member": update_staff_member,
    "delete_staff_member": delete_staff_member,
    "find_staff_member_by_name": find_staff_member_by_name,
    "get_unique_doctor": get_unique_doctor,
    "get_unique_staff_member": get_unique_staff_member,
    "find_patient_by_name": find_patient_by_name,
    # Funciones de Stripe
    "create_payment_link": create_payment_link,
    "retrieve_payment_link": retrieve_payment_link,
    "list_payments_by_metadata": list_payments_by_metadata,
    "create_payment_intent": create_payment_intent,
    "retrieve_payment_intent": retrieve_payment_intent,
    "refund_payment": refund_payment,
    "confirm_payment": confirm_payment,
    # Agrega más funciones si las tienes
    "imaginar_una_escena": imaginar_una_escena,
    "create_feedback": create_feedback,
    "guardar_datos": guardar_datos,
    # Funciones developer
    "buscar_archivos_y_carpetas_async": buscar_archivos_y_carpetas_async,
    "leer_archivo_async": leer_archivo_async,
    "crear_archivo_o_carpeta_async": crear_archivo_o_carpeta_async,
    # Función de datos de ticker
    "obtener_datos_ticker": obtener_datos_ticker,
    # Funciones de Google Sheets para ventas
    "save_lead_to_sheets": save_lead_to_sheets,
    "save_client_info_to_sheets": save_client_info_to_sheets,
    "save_client_media": save_client_media,
}
