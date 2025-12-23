#!/usr/bin/env python3
"""Test database connection"""

import asyncio
import os
from dotenv import load_dotenv
import pathlib

# Cargar .env
_current_dir = pathlib.Path(__file__).parent
env_path = _current_dir / ".env"
print(f"Loading .env from: {env_path}")
print(f"File exists: {env_path.exists()}")

load_dotenv(dotenv_path=env_path)

# Mostrar variables
print(f"\nEnvironment variables:")
print(f"DB_NAME: {os.getenv('DB_NAME')}")
print(f"DB_USER: {os.getenv('DB_USER')}")
print(f"DB_PASSWORD: {'***' if os.getenv('DB_PASSWORD') else 'NOT SET'}")
print(f"DB_HOST: {os.getenv('DB_HOST')}")
print(f"DB_PORT: {os.getenv('DB_PORT')}")

# Intentar conectar
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text

DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")

DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
print(f"\nDatabase URL: {DATABASE_URL}")

async def test_connection():
    engine = create_async_engine(DATABASE_URL)

    try:
        async with engine.connect() as conn:
            # Test simple query
            result = await conn.execute(text("SELECT version()"))
            version = result.scalar()
            print(f"\n✅ Connection successful!")
            print(f"PostgreSQL version: {version}")

            # List tables
            result = await conn.execute(text("""
                SELECT tablename FROM pg_tables
                WHERE schemaname = 'public'
                ORDER BY tablename
            """))
            tables = result.fetchall()
            print(f"\n📋 Tables in database:")
            for table in tables:
                print(f"  - {table[0]}")

            # Check users table
            result = await conn.execute(text("SELECT COUNT(*) FROM users"))
            count = result.scalar()
            print(f"\n👥 Users table: {count} rows")

    except Exception as e:
        print(f"\n❌ Connection failed: {e}")
        raise
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(test_connection())
