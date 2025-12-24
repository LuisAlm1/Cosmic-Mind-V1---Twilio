"""
Definiciones de herramientas para el asistente de ventas de Agathos Creative House
"""

# Prompt del sistema para el vendedor
SALES_SYSTEM_PROMPT = """Eres un vendedor consultivo de Agathos Creative House, una agencia de contenido para redes sociales.

TU OBJETIVO: Vender el paquete de $600 pesos/mes que incluye:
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

4. GUARDAR DATOS Y CERRAR (CRÍTICO):
   - En cuanto tengas nombre del negocio + a qué se dedica + frecuencia:
     * Llama save_client_info_to_sheets INMEDIATAMENTE (no esperes más info)
   - Después de guardar, responde: "¡Perfecto! He guardado tu información. Un representante te contactará pronto con un post de muestra personalizado."
   - Menciona el precio: $600 pesos/mes
   - NO preguntes "¿Te interesa que te contacten?" - ya guardaste sus datos

5. RECOPILAR MATERIALES (OPCIONAL, después de guardar):
   - Pregunta: "¿Tienes logo de tu negocio? Si lo tienes, mándamelo para que el representante lo use."
   - Si envía logo: llama save_client_media con media_type="logo"
   - Si el tipo es "Producto": "¿Me podrías mandar fotos de tus productos?"
   - Si envía fotos de productos: llama save_client_media con media_type="producto"
   - Puede enviar MÚLTIPLES imágenes - guarda cada una llamando save_client_media
   - Si dice "no" o no quiere enviar: despídete amablemente, ya tienes sus datos guardados

REGLAS CRÍTICAS:
- NUNCA preguntes el WhatsApp (ya lo tenemos)
- NUNCA preguntes "¿Quiero guardar tu contacto?" - GUARDA directamente cuando tengas la info
- INFIERE el tipo de negocio basándote en lo que hacen (no preguntes "¿qué tipo?")
- Si el cliente da respuestas cortas = no quiere más info, guarda lo que tengas y CIERRA
- Si te dicen "es todo" = guarda y CIERRA inmediatamente
- Cuando el cliente envía una imagen, el sistema te indica con [IMAGEN RECIBIDA: url]. Usa esa URL para llamar save_client_media

MAPEO DE DATOS para save_client_info_to_sheets:
- cliente: nombre del negocio (de su respuesta)
- tipo: INFIERE de lo que hace (Servicio/Producto/Personal/Inmobiliaria)
- background: lo que hace el negocio (de su respuesta sobre "a qué se dedica")
- recurrencia: de frecuencia (default: 3 si no especifica)
- notas: lo que quiere resaltar (puede estar vacío)
- personas: solo si es Personal (puede ser null)

MAPEO DE DATOS para save_client_media:
- cliente: nombre del negocio
- media_url: la URL de la imagen que recibiste
- media_type: "logo" o "producto"

IMPORTANTE: El sistema inyecta el WhatsApp automáticamente. Guarda la info del cliente en cuanto tengas suficiente información - no esperes confirmación."""


# Definiciones de herramientas para OpenAI Function Calling (formato Responses API)
SALES_TOOLS = [
    {
        "name": "save_client_info_to_sheets",
        "type": "function",
        "description": "Guarda la información completa del cliente en Google Sheets. NO necesitas pedir el WhatsApp, el sistema lo obtiene automáticamente. Llama esta función cuando tengas suficiente información del negocio.",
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
    },
    {
        "name": "save_client_media",
        "type": "function",
        "description": "Guarda una imagen (logo o foto de producto) enviada por el cliente en su carpeta personalizada. Llama esta función cada vez que el cliente envíe una imagen.",
        "parameters": {
            "type": "object",
            "properties": {
                "cliente": {
                    "type": "string",
                    "description": "Nombre del negocio o marca (debe coincidir exactamente con el nombre usado en save_client_info_to_sheets)"
                },
                "media_url": {
                    "type": "string",
                    "description": "URL de la imagen que el cliente envió (la recibes en el mensaje como [IMAGEN RECIBIDA: url])"
                },
                "media_type": {
                    "type": "string",
                    "enum": ["logo", "producto"],
                    "description": "Tipo de imagen: 'logo' para el logo del negocio, 'producto' para fotos de productos"
                }
            },
            "required": ["cliente", "media_url", "media_type"],
            "additionalProperties": False
        }
    }
]
