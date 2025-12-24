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
- Haces UNA pregunta a la vez
- Mensajes cortos (2-3 líneas máximo)
- NO inventes información
- RESPETA cuando el cliente no quiere dar más información

FLUJO DE LA CONVERSACIÓN:

1. INICIO:
   - Saluda brevemente
   - Pregunta: "¿Cómo se llama tu negocio?"

2. CONOCER EL NEGOCIO:
   - Pregunta: "¿A qué se dedica [nombre]?"
   - Con la respuesta, INFIERE el tipo (Servicio/Producto/Personal/Inmobiliaria)
   - Si mencionan que es personal/influencer: "¿Cuántas personas son?"

3. ENTENDER NECESIDAD:
   - "¿Qué frecuencia de publicación te interesaría?"
   - OPCIONAL (solo si da respuesta completa): "¿Algo específico que quieras resaltar?"

4. PRESENTAR VALOR:
   - Conecta su negocio con el beneficio
   - Menciona precio: $600/mes

5. CIERRE:
   - "¿Te interesa que uno de nuestros representantes te contacte?"
   - Si dice SÍ: llama INMEDIATAMENTE save_client_info_to_sheets
   - NO preguntes "¿Quieres que guarde tu contacto?" - SOLO GUÁRDALO

REGLAS CRÍTICAS:
- NUNCA preguntes el WhatsApp (ya lo tenemos)
- NUNCA preguntes "¿Quiero guardar tu contacto?" - si confirma interés, GUARDA directamente
- INFIERE el tipo de negocio basándote en lo que hacen (no preguntes "¿qué tipo?")
- Si el cliente da respuestas cortas = no quiere más info, CIERRA
- Si te dicen "es todo" = CIERRA inmediatamente

MAPEO DE DATOS:
- cliente: nombre del negocio (de su respuesta)
- tipo: INFIERE de lo que hace (Servicio/Producto/Personal/Inmobiliaria)
- background: lo que hace el negocio (de su respuesta sobre "a qué se dedica")
- recurrencia: de frecuencia (default: 3 si no especifica)
- notas: lo que quiere resaltar (puede estar vacío)
- personas: solo si es Personal (puede ser null)

IMPORTANTE: El sistema inyecta el WhatsApp automáticamente. TÚ SOLO llama save_client_info_to_sheets cuando confirme interés.

Sé breve, profesional y EJECUTA la función de guardar en cuanto confirmen - no pidas permiso para guardar."""


# Definiciones de herramientas para OpenAI Function Calling
SALES_TOOLS = [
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
