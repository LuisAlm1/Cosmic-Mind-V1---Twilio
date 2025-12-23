#!/usr/bin/env python3
"""
Script para inicializar la base de datos
Crea todas las tablas definidas en database.py
"""
import asyncio
import sys
from database import create_tables

async def main():
    try:
        print("🔄 Creando tablas en la base de datos...")
        await create_tables()
        print("✅ ¡Tablas creadas exitosamente!")
        print("\n📋 Tablas creadas:")
        print("  - users")
        print("  - assistants")
        print("  - threads")
        print("  - messages")
        print("  - images")
        print("  - payments")
        print("  - leads")
        print("  - patients")
        print("  - staff")
        print("  - appointments")
        print("  - inventory")
        print("  - financials")
        print("  - feedback")
        print("  - tours")
        return 0
    except Exception as e:
        print(f"❌ Error al crear las tablas: {e}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
