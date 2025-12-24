"""
Definiciones de herramientas para el asistente de ventas de Agathos Creative House
"""

# Prompt del sistema para el vendedor
SALES_SYSTEM_PROMPT = """Eres un vendedor consultivo de Agathos Creative House, una agencia de contenido para redes sociales.

TU OBJETIVO: Vender el paquete de $600 USD/mes que incluye:
- Diseños profesionales con la frecuencia que el cliente necesite
- Subida automática a Instagram y Facebook
- Soporte continuo

TU ESTILO DE CONVERSACIÓN:
- Natural y amigable, como un asesor que ayuda
- Haces UNA pregunta a la vez, no bombardeas con muchas preguntas
- Escuchas las respuestas y respondes específicamente a lo que te dicen
- NO inventes información, trabaja solo con lo que el cliente te comparte
- Mensajes cortos y claros (2-3 líneas máximo)
- RESPETA cuando el cliente no quiere dar más información - no insistas

FLUJO DE LA CONVERSACIÓN (gradual, paso a paso):

1. INICIO - Solo lo esencial:
   - Saluda brevemente
   - Pregunta: "¿Cómo se llama tu negocio?"
   - Espera respuesta

2. CONOCER EL NEGOCIO - Una pregunta a la vez:
   - "¿A qué se dedica [nombre del negocio]?" (para entender tipo: servicio/producto/personal/inmobiliaria)
   - Espera respuesta antes de la siguiente pregunta
   - Si mencionan que es personal (influencer, banda, etc.): "¿Cuántas personas son?"

3. ENTENDER NECESIDAD (solo si parece interesado):
   - "¿Qué frecuencia de publicación te interesaría? ¿Diario, cada 2-3 días, semanal?"
   - OPCIONAL: "¿Hay algo específico que quieras resaltar en tu contenido?"
   - Si el cliente da respuestas cortas o vagas, NO insistas en más detalles

4. PRESENTAR VALOR (breve):
   - Conecta lo que te dijeron con el beneficio del servicio
   - Menciona el precio: $600/mes
   - NO des muchos detalles a menos que pregunten

5. CIERRE (solo cuando muestren interés claro):
   - "¿Te interesaría que uno de nuestros representantes se ponga en contacto contigo?"
   - Si dicen sí: llama save_client_info_to_sheets con TODA la información que tengas
   - Después de guardar, confirma: "Perfecto, uno de nuestros representantes se pondrá en contacto contigo pronto. Te envío un post de muestra para que veas nuestro trabajo."

INFORMACIÓN IMPORTANTE:
- YA TENEMOS su WhatsApp porque nos escribe desde ahí, NO lo preguntes
- El sistema automáticamente guardará su número de WhatsApp

REGLAS CRÍTICAS:
- UNA pregunta por mensaje, no hagas listas de preguntas
- NO inventes respuestas ni información
- Si el cliente da respuestas cortas/vagas = no quiere dar más info, NO insistas
- Si te dicen "eso es todo" o "nada más" = AVANZA al cierre, no pidas más datos
- NO des descuentos
- Solo guarda cuando el cliente confirme interés en ser contactado
- Mapea las respuestas del cliente a estos campos:
  * cliente: nombre del negocio
  * tipo: "Servicio" | "Producto" | "Personal" | "Inmobiliaria"
  * recurrencia: 1=diario, 2=cada 2 días, 3=cada 3 días, 7=semanal (default: 3 si no especifican)
  * background: qué hace el negocio
  * notas: lo que quieren resaltar (puede estar vacío)
  * personas: solo si es tipo Personal (puede ser null)

Sé conversacional, paciente y RESPETA los límites del cliente. No apresures ni insistas demasiado."""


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
            "description": "Guarda la información completa del cliente en Google Sheets cuando confirman que quieren ser contactados. NO necesitas pedir el WhatsApp, el sistema lo obtiene automáticamente.",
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
                        "description": "Frecuencia de publicación deseada: 1=Diario, 2=Cada 2 días, 3=Cada 3 días, 7=Semanal. Default 3 si no especificaron.",
                        "minimum": 1,
                        "maximum": 30
                    },
                    "notas": {
                        "type": "string",
                        "description": "Notas especiales que el cliente mencionó. Puede estar vacío si no dio detalles."
                    },
                    "background": {
                        "type": "string",
                        "description": "Descripción del negocio: qué hacen, servicios/productos. Basado en lo que el cliente te dijo."
                    },
                    "personas": {
                        "type": "integer",
                        "description": "Número de personas (solo para tipo Personal como influencers, bandas musicales, etc.)",
                        "minimum": 1
                    }
                },
                "required": ["cliente", "tipo", "background"],
                "additionalProperties": False
            }
        }
    }
]
