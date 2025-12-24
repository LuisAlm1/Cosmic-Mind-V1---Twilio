"""
Generador de contenido para redes sociales
Adaptado del pipeline de KNIME
"""
import logging
import hashlib
from datetime import datetime

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════════════════════
#  CONTEXTO SEMÁNTICO POR INDUSTRIA
# ═══════════════════════════════════════════════════════════════════════════════

INDUSTRY_CONTEXT = {
    "beauty": {
        "nombre": "Belleza / Cosmetología / Medical Spa",
        "ambiente_real": [
            "Cabina de tratamiento facial con camilla reclinable tapizada en blanco, beige o gris claro",
            "Equipo médico-estético reconocible: dispositivos de radiofrecuencia, microdermoabrasión, LED therapy, láser IPL, ultrasonido facial",
            "Iluminación suave y difusa tipo spa, luz natural filtrada o paneles LED de luz fría",
            "Mobiliario clínico premium: carritos de acero inoxidable con ruedas pequeñas, vitrinas de cristal con productos",
        ],
        "evitar_estrictamente": [
            "Cables gruesos de colores brillantes (naranja, verde neón) - parecen de construcción",
            "Mangueras industriales o de plomería",
            "Equipo que parezca de hospital/quirófano (monitores de signos vitales, tanques de oxígeno)",
        ],
        "mood": "Confianza científica + calidez de spa.",
    },

    "services": {
        "nombre": "Servicios Técnicos / Instalaciones / Mantenimiento",
        "ambiente_real": [
            "Espacio de trabajo real: oficina, bodega organizada, site de instalación",
            "Herramientas profesionales organizadas y limpias",
            "Uniformes con logo de la empresa (polo o camisa de trabajo)",
        ],
        "evitar_estrictamente": [
            "Poses artificiales o forzadas",
            "Herramientas genéricas que no corresponden al servicio",
        ],
        "mood": "Profesionalismo técnico + confiabilidad.",
    },

    "food": {
        "nombre": "Alimentos y Bebidas / Restaurantes",
        "ambiente_real": [
            "Cocina profesional con acero inoxidable, o ambiente de restaurante acogedor",
            "Iluminación cálida que realce los colores de la comida",
        ],
        "evitar_estrictamente": [
            "Comida que se vea artificial o de plástico",
            "Iluminación fría de fluorescente",
        ],
        "mood": "Apetitoso + auténtico.",
    },

    "general": {
        "nombre": "General / Otros",
        "ambiente_real": [
            "Contexto apropiado al producto o servicio específico",
            "Iluminación profesional que favorezca al sujeto",
        ],
        "evitar_estrictamente": [
            "Estética genérica de stock photo",
            "Poses forzadas y sonrisas falsas",
        ],
        "mood": "Autenticidad + profesionalismo.",
    },
}

# ═══════════════════════════════════════════════════════════════════════════════
#  FRAMEWORKS DE GROWTH
# ═══════════════════════════════════════════════════════════════════════════════

GROWTH_FRAMEWORKS = {
    "instagram": {
        "hooks": [
            "Pregunta que genera curiosidad",
            "Dato impactante sobre la industria",
            "Beneficio específico y tangible",
            "Historia de transformación real",
            "Problema común que resuelves",
        ],
    },
    "facebook": {
        "hooks": [
            "Historia con lección aprendida",
            "Pregunta que activa la nostalgia",
            "Recurso gratuito valioso",
            "Opinión fundamentada sobre tendencia",
        ],
    }
}

def detect_industry(cliente: str, background: str, notas: str) -> str:
    """Detecta la industria para seleccionar contexto semántico apropiado."""
    text = f"{cliente} {background} {notas}".lower()

    industries = {
        "beauty": ["belleza", "cosmético", "skincare", "makeup", "estética", "spa", "salón",
                   "cosmetolog", "dermatolog", "facial", "tratamiento", "piel"],
        "services": ["instalación", "reparación", "técnico", "mantenimiento", "servicio",
                     "cableado", "redes", "cctv", "cámaras", "electricista", "plomero"],
        "food": ["restaurante", "comida", "food", "café", "bebida", "cocina", "chef"],
    }

    for industry, keywords in industries.items():
        if any(kw in text for kw in keywords):
            return industry
    return "general"

def get_deterministic_hook(hooks: list, seed_string: str) -> str:
    """Selecciona hook de forma determinística basada en un seed."""
    if not hooks:
        return ""
    hash_val = int(hashlib.md5(seed_string.encode()).hexdigest(), 16)
    return hooks[hash_val % len(hooks)]

def generate_content_prompt(
    cliente: str,
    tipo: str,
    background: str,
    notas: str = "",
    recurrencia: int = 1
) -> dict:
    """
    Genera el prompt completo para crear contenido de redes sociales.

    Returns:
        dict con:
        - image_prompt: Prompt para generación de imagen (en inglés)
        - industry: Industria detectada
        - full_prompt: Prompt completo para referencia
    """
    try:
        # Detectar industria
        industry = detect_industry(cliente, background, notas)
        ctx = INDUSTRY_CONTEXT.get(industry, INDUSTRY_CONTEXT["general"])

        # Construir contexto de industria
        ambiente = "\n".join(f"  • {item}" for item in ctx.get("ambiente_real", []))
        evitar = "\n".join(f"  • {item}" for item in ctx.get("evitar_estrictamente", []))

        # Hooks determinísticos
        seed = f"{cliente}_{datetime.now().strftime('%Y%m%d')}"
        ig_hook = get_deterministic_hook(GROWTH_FRAMEWORKS['instagram']['hooks'], seed + "_ig")
        fb_hook = get_deterministic_hook(GROWTH_FRAMEWORKS['facebook']['hooks'], seed + "_fb")

        # Construir el prompt completo
        full_prompt = f"""# BRIEF DE CONTENIDO PARA REDES SOCIALES

## 🎯 MARCA
**Cliente:** "{cliente}"
**Tipo:** {tipo}

---

## 🎨 DIRECCIÓN VISUAL

### 🏢 INDUSTRIA: {ctx['nombre']}

**AMBIENTE Y ESCENARIO (qué debe verse):**
{ambiente}

**⛔ EVITAR ESTRICTAMENTE:**
{evitar}

**MOOD/ATMÓSFERA:** {ctx.get('mood', 'Profesionalismo + autenticidad')}

### 📝 TEXTO EN IMAGEN:
- UNA frase completa que comunique el valor principal
- Integrado naturalmente en el entorno
- Verificar que cada palabra esté COMPLETA y LEGIBLE
- La frase debe ser relevante al servicio/producto

### ⚠️ ANTI AI-SLOP - PROHIBIDO:
- Gradientes púrpura/rosa genéricos
- Personas con sonrisas forzadas de stock photo
- Iluminación plana sin dirección
- Estética de render 3D o ilustración cartoon

---

## 📋 CONTEXTO DE CAMPAÑA
- **Fecha**: {datetime.now().strftime('%Y-%m-%d')}
- **Notas del cliente**: {notas if notas else 'Sin notas específicas'}
- **Background**: {background if background else 'Sin background adicional'}
- **Frecuencia**: {'Diario' if recurrencia == 1 else f'Cada {recurrencia} días'}

---

## 📈 ESTRATEGIA DE GROWTH

### Instagram
- **Hook sugerido**: {ig_hook}
- **Longitud óptima**: 150-200 palabras para máximo engagement

### Facebook
- **Hook sugerido**: {fb_hook}
- **Longitud óptima**: 80-150 palabras (corto) o 400-600 (storytelling)

---

## 📤 FORMATO DE SALIDA

⚠️ TODO EN ESPAÑOL MEXICANO excepto el prompt de imagen que va en INGLÉS.

Responde ÚNICAMENTE con JSON válido:

```json
{{
  "image_prompt": "Detailed prompt in ENGLISH. MUST INCLUDE: 1) Specific industry environment description. 2) Cinematic lighting specifications. 3) Composition and framing. 4) Mood and atmosphere. 5) ONE COMPLETE SPANISH PHRASE that will appear as text in the image (e.g., 'Ciencia para tu piel'). MINIMUM 120 words. || NEGATIVE PROMPT: [list of things to avoid]",
  "instagram": {{
    "caption": "Caption con hook potente, valor y CTA. EN ESPAÑOL MEXICANO.",
    "hashtags": "5-8 hashtags estratégicos EN ESPAÑOL"
  }},
  "facebook": {{
    "copy": "Texto optimizado para FB. EN ESPAÑOL MEXICANO.",
    "headline": "Headline corto y poderoso. EN ESPAÑOL MEXICANO."
  }}
}}
```

🎬 GENERA contenido que detenga el scroll, se vea auténtico a la industria, y genere engagement real.
"""

        # Devolver solo lo esencial (no el full_prompt completo para evitar overflow)
        return {
            "full_prompt": full_prompt,  # Se usa solo para OpenAI, no se guarda en BD
            "industry": industry,
            "cliente": cliente,
            "success": True
        }

    except Exception as e:
        logger.error(f"Error generando prompt de contenido: {e}")
        return {
            "success": False,
            "error": str(e)
        }
