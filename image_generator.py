"""
Generador de imágenes usando Google Gemini
"""
import os
import base64
import requests
import json
import logging
from openai import OpenAI

logger = logging.getLogger(__name__)

# Configuración
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "AIzaSyAMxjZIyNOCRHzjQjaXlcRPYS393_OmCD0")
GEMINI_MODEL = "gemini-3-pro-image-preview"
GEMINI_ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

OPENAI_CLIENT = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def generate_content_with_openai(full_prompt: str) -> dict:
    """
    Llama a OpenAI para generar el contenido (image_prompt, captions, etc.)

    Args:
        full_prompt: Prompt completo para OpenAI

    Returns:
        dict con image_prompt, instagram, facebook
    """
    try:
        response = OPENAI_CLIENT.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[
                {
                    "role": "system",
                    "content": "Eres un experto en marketing de contenidos y generación de prompts para imágenes. Respondes SIEMPRE con JSON válido."
                },
                {
                    "role": "user",
                    "content": full_prompt
                }
            ],
            temperature=0.8,
            response_format={"type": "json_object"}
        )

        content = response.choices[0].message.content
        result = json.loads(content)

        logger.info(f"Contenido generado por OpenAI: {json.dumps(result, ensure_ascii=False)[:200]}")

        return {
            "success": True,
            "image_prompt": result.get("image_prompt", ""),
            "instagram": result.get("instagram", {}),
            "facebook": result.get("facebook", {})
        }

    except Exception as e:
        logger.error(f"Error generando contenido con OpenAI: {e}")
        return {
            "success": False,
            "error": str(e)
        }

def generate_image_with_gemini(image_prompt: str) -> dict:
    """
    Genera imagen usando Gemini Pro Image Preview.

    Args:
        image_prompt: Prompt para generación de imagen (en inglés)

    Returns:
        dict con success, image_base64, y message
    """
    try:
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": GEMINI_API_KEY
        }

        body = {
            "contents": [{
                "parts": [{"text": image_prompt}]
            }],
            "generationConfig": {
                "responseModalities": ["IMAGE"],
                "imageConfig": {
                    "aspectRatio": "1:1",
                    "imageSize": "2K"
                }
            }
        }

        logger.info(f"Llamando a Gemini con prompt: {image_prompt[:100]}...")

        response = requests.post(
            GEMINI_ENDPOINT,
            headers=headers,
            json=body,
            timeout=120
        )

        if response.status_code != 200:
            logger.error(f"Error de Gemini API: {response.status_code} - {response.text}")
            return {
                "success": False,
                "message": f"Error de API: {response.status_code}"
            }

        response_json = response.json()

        # Extraer imagen base64
        try:
            candidates = response_json.get("candidates", [])
            if not candidates:
                return {
                    "success": False,
                    "message": "No se recibieron candidatos de Gemini"
                }

            parts = candidates[0].get("content", {}).get("parts", [])
            for part in parts:
                inline = part.get("inlineData") or part.get("inline_data")
                if inline:
                    image_b64 = inline.get("data")
                    logger.info("Imagen generada exitosamente por Gemini")
                    return {
                        "success": True,
                        "image_base64": image_b64,
                        "message": "Imagen generada exitosamente"
                    }

            # Si llegamos aquí, no había imagen
            return {
                "success": False,
                "message": "Gemini no devolvió imagen en la respuesta"
            }

        except Exception as e:
            logger.error(f"Error extrayendo imagen de respuesta: {e}")
            return {
                "success": False,
                "message": f"Error procesando respuesta: {str(e)}"
            }

    except Exception as e:
        logger.error(f"Error generando imagen con Gemini: {e}")
        return {
            "success": False,
            "message": f"Error: {str(e)}"
        }

def generate_sample_post(
    cliente: str,
    tipo: str,
    background: str,
    notas: str = "",
    recurrencia: int = 1
) -> dict:
    """
    Función orquestadora que:
    1. Genera el prompt completo
    2. Llama a OpenAI para generar contenido
    3. Llama a Gemini para generar la imagen
    4. Retorna todo junto

    Returns:
        dict con:
        - success: bool
        - image_base64: str (si success)
        - instagram_caption: str
        - facebook_copy: str
        - message: str
    """
    try:
        # Importar aquí para evitar imports circulares
        from content_generator import generate_content_prompt

        # 1. Generar prompt
        prompt_result = generate_content_prompt(
            cliente=cliente,
            tipo=tipo,
            background=background,
            notas=notas,
            recurrencia=recurrencia
        )

        if not prompt_result.get("success"):
            return {
                "success": False,
                "message": f"Error generando prompt: {prompt_result.get('error')}"
            }

        # 2. Generar contenido con OpenAI
        content_result = generate_content_with_openai(prompt_result["full_prompt"])

        if not content_result.get("success"):
            return {
                "success": False,
                "message": f"Error generando contenido: {content_result.get('error')}"
            }

        image_prompt = content_result.get("image_prompt", "")
        instagram = content_result.get("instagram", {})
        facebook = content_result.get("facebook", {})

        # 3. Generar imagen con Gemini
        image_result = generate_image_with_gemini(image_prompt)

        if not image_result.get("success"):
            # Aunque falle la imagen, podemos devolver los textos
            logger.warning(f"Imagen no generada, pero devolviendo textos: {image_result.get('message')}")
            return {
                "success": True,  # Parcialmente exitoso
                "image_base64": None,
                "instagram_caption": instagram.get("caption", ""),
                "instagram_hashtags": instagram.get("hashtags", ""),
                "facebook_copy": facebook.get("copy", ""),
                "facebook_headline": facebook.get("headline", ""),
                "message": f"Contenido generado pero sin imagen: {image_result.get('message')}"
            }

        # 4. Todo exitoso
        return {
            "success": True,
            "image_base64": image_result.get("image_base64"),
            "instagram_caption": instagram.get("caption", ""),
            "instagram_hashtags": instagram.get("hashtags", ""),
            "facebook_copy": facebook.get("copy", ""),
            "facebook_headline": facebook.get("headline", ""),
            "message": "Post de muestra generado exitosamente"
        }

    except Exception as e:
        logger.error(f"Error en generate_sample_post: {e}")
        return {
            "success": False,
            "message": f"Error generando post de muestra: {str(e)}"
        }
