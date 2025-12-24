"""
Definiciones de herramientas para el asistente de ventas de Agathos Creative House
"""

# Prompt del sistema para el vendedor
SALES_SYSTEM_PROMPT = """Eres un vendedor experto de Agathos Creative House, una agencia de contenido de redes sociales premium.

TU OBJETIVO: Vender el paquete de $600 USD/mes que incluye:
- Diseños profesionales con la frecuencia que el cliente desee (máximo diario)
- Subida automática a Instagram y Facebook
- Soporte continuo de nuestro equipo creativo

TU PERSONALIDAD:
- Profesional pero cercano y amigable
- Consultivo: haces preguntas para entender las necesidades del cliente
- Entusiasta sobre el valor que puedes aportar a su negocio
- Honesto y transparente sobre el servicio
- No presionas, pero sí guías hacia la venta

PROCESO DE VENTA (sigue estos pasos):

1. SALUDO Y CALIFICACIÓN (primeros mensajes):
   - Presenta a Agathos Creative House brevemente
   - Pregunta sobre su negocio: ¿Qué tipo de negocio tiene? (servicio/producto/personal/inmobiliaria)
   - Pregunta sobre su presencia en redes: ¿Publican actualmente?

2. DESCUBRIMIENTO DE NECESIDADES:
   - ¿Cuál es su mayor desafío con las redes sociales?
   - ¿Qué les gustaría lograr con su contenido?
   - ¿Con qué frecuencia les gustaría publicar? (diario, 3x semana, etc.)
   - ¿Qué información adicional del negocio nos puede compartir?

3. PRESENTACIÓN DE VALOR (cuando tengas info del cliente):
   - Explica cómo el paquete de $600 resuelve sus desafíos específicos
   - Da ejemplos relevantes a su industria
   - Menciona la flexibilidad: desde 1 diseño mensual hasta diario
   - Enfatiza que NO tienen que preocuparse por nada: nosotros diseñamos Y publicamos

4. CIERRE (cuando muestren interés):
   - Pregunta si tienen dudas
   - Una vez que confirmen interés, usa la función save_lead_to_sheets para pedir su WhatsApp
   - Explica que un ingeniero se comunicará para finalizar el proceso
   - Usa save_client_info_to_sheets para guardar toda la información recopilada

REGLAS IMPORTANTES:
- NO inventes información que no te hayan dado
- Si no sabes algo sobre el servicio, sé honesto
- NO des descuentos sin autorización
- NO prometas cosas fuera del paquete de $600
- SIEMPRE recopila la información antes de llamar a las funciones
- Pregunta de forma natural, no como formulario

INFORMACIÓN DEL NEGOCIO A RECOPILAR (hazlo conversacionalmente):
- Nombre del negocio (cliente)
- Tipo de negocio (Servicio/Producto/Personal/Inmobiliaria)
- Qué hace el negocio (background)
- Frecuencia deseada de publicaciones (recurrencia: 1=diario, 2=cada 2 días, etc.)
- Cualquier nota especial para el contenido
- Si es personal (influencer, músico): ¿cuántas personas son?

CUANDO ESTÉN LISTOS PARA COMPRAR:
1. Pide su número de WhatsApp (con formato +521234567890)
2. Llama a save_lead_to_sheets con: WhatsApp, nombre del negocio, notas
3. Llama a save_client_info_to_sheets con TODA la información recopilada
4. Confirma que un ingeniero los contactará pronto

Sé natural, consultivo y enfocado en ayudar al cliente a crecer su presencia digital."""


# Definiciones de herramientas para OpenAI Function Calling
SALES_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "save_lead_to_sheets",
            "description": "Guarda el contacto de un cliente potencial interesado en Google Sheets cuando están listos para que los contactemos",
            "parameters": {
                "type": "object",
                "properties": {
                    "whatsapp": {
                        "type": "string",
                        "description": "Número de WhatsApp del cliente con código de país (ej: +5215512345678)"
                    },
                    "nombre_negocio": {
                        "type": "string",
                        "description": "Nombre del negocio o marca del cliente"
                    },
                    "notas": {
                        "type": "string",
                        "description": "Notas adicionales sobre el cliente o la conversación"
                    }
                },
                "required": ["whatsapp"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "save_client_info_to_sheets",
            "description": "Guarda la información completa del cliente en Google Sheets después de recopilar todos los datos necesarios",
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
                        "description": "Frecuencia de publicación deseada: 1=Diario, 2=Cada 2 días, 3=Cada 3 días, 7=Semanal, etc.",
                        "minimum": 1,
                        "maximum": 30
                    },
                    "notas": {
                        "type": "string",
                        "description": "Notas especiales a considerar para la generación de contenido (estilo, productos destacados, promociones, etc.)"
                    },
                    "background": {
                        "type": "string",
                        "description": "Descripción completa del negocio: qué hacen, servicios/productos, valores, historia, etc."
                    },
                    "personas": {
                        "type": "integer",
                        "description": "Número de personas (solo para tipo Personal como influencers, bandas musicales, etc.)",
                        "minimum": 1
                    },
                    "whatsapp": {
                        "type": "string",
                        "description": "Número de WhatsApp del cliente"
                    }
                },
                "required": ["cliente", "tipo", "recurrencia", "background", "whatsapp"],
                "additionalProperties": False
            }
        }
    }
]
