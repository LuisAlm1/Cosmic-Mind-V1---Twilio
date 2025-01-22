#sanitize_filenames.py
import os
import re
import unicodedata

def sanitize_filename(filename):
    """
    Sanitiza el nombre del archivo eliminando caracteres no permitidos y
    evitando secuencias problemáticas como '..'.
    """
    # Normalizar a forma NFC para precomponer caracteres
    filename = unicodedata.normalize('NFC', filename)
    # Eliminar acentos y caracteres de combinación
    filename = ''.join(
        c for c in unicodedata.normalize('NFD', filename)
        if unicodedata.category(c) != 'Mn'
    )
    # Reemplazar cualquier secuencia de puntos por un solo punto
    filename = re.sub(r'\.+', '.', filename)
    # Reemplazar caracteres no permitidos por guiones bajos
    filename = re.sub(r'[^\w\.-]', '_', filename)
    # Convertir a ASCII para eliminar cualquier carácter no ASCII restante
    filename = filename.encode('ascii', 'ignore').decode('ascii')
    return filename
