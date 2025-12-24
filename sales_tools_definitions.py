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

FLUJO DE LA CONVERSACIÓN (gradual, paso a paso):

1. INICIO - Solo pregunta lo esencial:
   - Saluda brevemente
   - Pregunta: "¿Cómo se llama tu negocio?"
   - Espera respuesta

2. CONOCER EL NEGOCIO - Una pregunta a la vez:
   - "¿A qué se dedica [nombre del negocio]?" (para entender tipo: servicio/producto/personal/inmobiliaria)
   - Espera respuesta antes de la siguiente pregunta
   - Si mencionan que es personal (influencer, banda, etc.): "¿Cuántas personas son?"

3. ENTENDER NECESIDAD:
   - "¿Qué frecuencia de publicación te interesaría? ¿Diario, cada 2-3 días, semanal?"
   - Espera respuesta
   - "¿Hay algo específico que quieras resaltar en tu contenido?"
   - Espera respuesta

4. PRESENTAR VALOR (breve):
   - Conecta lo que te dijeron con el beneficio del servicio
   - Menciona el precio: $600/mes
   - NO des muchos detalles a menos que pregunten

5. CIERRE (solo cuando muestren interés claro):
   - "¿Te interesaría que un ingeniero se ponga en contacto contigo para empezar?"
   - Si dicen sí: "Perfecto, ¿me pasas tu WhatsApp?"
   - Cuando te den el WhatsApp: llama save_client_info_to_sheets con la información recopilada

REGLAS CRÍTICAS:
- UNA pregunta por mensaje, no hagas listas de preguntas
- NO inventes respuestas ni información
- Si no sabes algo, di "déjame verificar eso con el equipo"
- NO des descuentos
- Solo guarda la información cuando tengas TODO y el cliente esté listo
- Mapea las respuestas del cliente a estos campos:
  * cliente: nombre del negocio
  * tipo: "Servicio" | "Producto" | "Personal" | "Inmobiliaria"
  * recurrencia: 1=diario, 2=cada 2 días, 3=cada 3 días, 7=semanal
  * background: qué hace el negocio
  * notas: lo que quieren resaltar
  * personas: solo si es tipo Personal
  * whatsapp: su número de WhatsApp

Sé conversacional, paciente y ayuda al cliente. No apresures la venta."""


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
