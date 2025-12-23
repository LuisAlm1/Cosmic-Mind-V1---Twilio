#!/usr/bin/env python3
"""
Script para inicializar la base de datos de CosmicMind
Crea todas las tablas necesarias
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine
from database import Base, User, Assistant, Conversation, Message, Image, Payment

# Cargar variables de entorno
import pathlib
_current_dir = pathlib.Path(__file__).parent
load_dotenv(dotenv_path=_current_dir / ".env")

# Configuración de la base de datos
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")

DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

print(f"🔧 Conectando a la base de datos...")
print(f"   Host: {DB_HOST}:{DB_PORT}")
print(f"   Database: {DB_NAME}")
print(f"   User: {DB_USER}")
print()

async def init_db():
    """Inicializa la base de datos creando todas las tablas"""

    # Crear engine
    engine = create_async_engine(
        DATABASE_URL,
        echo=True,  # Mostrar SQL generado
    )

    try:
        print("📋 Creando tablas...")
        print()

        # Crear todas las tablas
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        print()
        print("✅ ¡Base de datos inicializada correctamente!")
        print()
        print("Tablas creadas:")
        print("  - users")
        print("  - assistants")
        print("  - conversations")
        print("  - messages")
        print("  - images")
        print("  - payments")
        print()

    except Exception as e:
        print(f"❌ Error al inicializar la base de datos: {e}")
        raise
    finally:
        await engine.dispose()

if __name__ == "__main__":
    print("=" * 60)
    print("  CosmicMind - Inicialización de Base de Datos")
    print("=" * 60)
    print()

    asyncio.run(init_db())

    print("=" * 60)
    print("  Puedes iniciar tu aplicación ahora con:")
    print("  ./start-daemon.sh")
    print("=" * 60)
