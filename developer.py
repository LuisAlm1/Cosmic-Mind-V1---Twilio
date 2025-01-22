import os
import aiofiles
import logging

# Configuración básica de logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

async def buscar_archivos_y_carpetas_async(directorio, extensiones=None):
    """
    Busca archivos y carpetas de forma asíncrona en un directorio y sus subdirectorios.

    Args:
        directorio (str): Ruta del directorio inicial.
        extensiones (list[str], opcional): Lista de extensiones a buscar. Si es None, se buscan todos los archivos.

    Returns:
        tuple: Dos listas:
            - archivos_encontrados (list[str]): Rutas absolutas de los archivos encontrados.
            - carpetas_encontradas (list[str]): Rutas absolutas de las carpetas encontradas.
    """
    archivos_encontrados = []
    carpetas_encontradas = []
    try:
        for root, dirs, files in os.walk(directorio):
            # Agregar todas las carpetas encontradas
            carpetas_encontradas.extend([os.path.join(root, d) for d in dirs])
            # Agregar todos los archivos encontrados, filtrando por extensión si es necesario
            archivos_encontrados.extend(
                os.path.join(root, f) for f in files if not extensiones or any(f.endswith(ext) for ext in extensiones)
            )
        logger.info(f"Archivos encontrados: {len(archivos_encontrados)}, Carpetas encontradas: {len(carpetas_encontradas)}")
        return archivos_encontrados, carpetas_encontradas
    except Exception as e:
        logger.error(f"Error buscando archivos y carpetas en {directorio}: {e}")
        raise RuntimeError(f"Error buscando archivos y carpetas en {directorio}: {e}")

async def leer_archivo_async(ruta_archivo):
    """
    Lee el contenido de un archivo de forma asíncrona.

    Args:
        ruta_archivo (str): Ruta completa del archivo a leer.

    Returns:
        str: Contenido del archivo.
    """
    try:
        async with aiofiles.open(ruta_archivo, mode='r', encoding='utf-8') as archivo:
            contenido = await archivo.read()
            logger.info(f"Archivo leído exitosamente: {ruta_archivo}")
            return contenido
    except FileNotFoundError:
        logger.error(f"El archivo '{ruta_archivo}' no existe.")
        raise FileNotFoundError(f"El archivo '{ruta_archivo}' no existe.")
    except Exception as e:
        logger.error(f"Error leyendo el archivo '{ruta_archivo}': {e}")
        raise IOError(f"Error leyendo el archivo '{ruta_archivo}': {e}")

async def crear_archivo_o_carpeta_async(ruta, contenido=None):
    """
    Crea un archivo o una carpeta de forma asíncrona.

    Args:
        ruta (str): Ruta completa donde se creará el archivo o carpeta.
        contenido (str, opcional): Contenido a escribir en el archivo. Si es None, se crea una carpeta.

    Returns:
        str: Mensaje de éxito.
    """
    try:
        if contenido is None:
            os.makedirs(ruta, exist_ok=True)
            logger.info(f"Carpeta creada: {ruta}")
            return f"Carpeta creada: {ruta}"
        else:
            async with aiofiles.open(ruta, mode='w', encoding='utf-8') as archivo:
                await archivo.write(contenido)
                logger.info(f"Archivo creado: {ruta}")
                return f"Archivo creado: {ruta}"
    except Exception as e:
        logger.error(f"Error creando archivo o carpeta en '{ruta}': {e}")
        raise IOError(f"Error creando archivo o carpeta en '{ruta}': {e}")

# Pruebas locales
if __name__ == "__main__":
    import asyncio

    async def pruebas():
        directorio = "/root/IO/CosmicMind"

        print("Buscando archivos y carpetas...")
        archivos, carpetas = await buscar_archivos_y_carpetas_async(directorio, extensiones=[".py", ".json"])
        print("Archivos encontrados:", archivos)
        print("Carpetas encontradas:", carpetas)

        archivo_prueba = "/root/IO/CosmicMind/example.json"
        contenido_prueba = '{"key": "value"}'

        print("\nLeyendo archivo...")
        try:
            contenido = await leer_archivo_async(archivo_prueba)
            print("Contenido del archivo:", contenido)
        except FileNotFoundError as e:
            print(e)

        print("\nCreando archivo...")
        mensaje_archivo = await crear_archivo_o_carpeta_async(archivo_prueba, contenido=contenido_prueba)
        print(mensaje_archivo)

        print("\nCreando carpeta...")
        mensaje_carpeta = await crear_archivo_o_carpeta_async("/root/IO/CosmicMind/nueva_carpeta")
        print(mensaje_carpeta)

    asyncio.run(pruebas())
