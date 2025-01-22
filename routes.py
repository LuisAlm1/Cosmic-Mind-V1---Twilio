# routes.py

from quart import Blueprint, jsonify
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from database import get_session, User, Thread, Message, Assistant
routes_bp = Blueprint('routes', __name__)

@routes_bp.route('/prueba/users', methods=['GET'])
async def get_users():
    """Obtener la lista de todos los usuarios."""
    async with get_session() as session:
        result = await session.execute(select(User))
        users = result.scalars().all()
        users_list = [user.to_dict() for user in users]
        return jsonify(users_list), 200

@routes_bp.route('/prueba/threads', methods=['GET'])
async def get_threads():
    """Obtener la lista de todos los threads."""
    async with get_session() as session:
        result = await session.execute(select(Thread))
        threads = result.scalars().all()
        threads_list = [thread.to_dict() for thread in threads]
        return jsonify(threads_list), 200

@routes_bp.route('/prueba/messages', methods=['GET'])
async def get_messages():
    """Obtener la lista de todos los mensajes."""
    async with get_session() as session:
        result = await session.execute(select(Message))
        messages = result.scalars().all()
        messages_list = [message.to_dict() for message in messages]
        return jsonify(messages_list), 200

@routes_bp.route('/prueba/threads/<int:thread_id>/messages', methods=['GET'])
async def get_thread_messages(thread_id):
    """Obtener los mensajes de un thread específico."""
    async with get_session() as session:
        result = await session.execute(select(Message).filter_by(thread_id=thread_id))
        messages = result.scalars().all()
        messages_list = [message.to_dict() for message in messages]
        return jsonify(messages_list), 200

@routes_bp.route('/prueba/users_with_conversations', methods=['GET'])
async def get_users_with_conversations():
    """Obtener usuarios con sus threads y mensajes."""
    async with get_session() as session:
        result = await session.execute(select(User).options(
            selectinload(User.threads).options(
                selectinload(Thread.messages)
            )
        ))
        users = result.scalars().all()

        users_list = []
        for user in users:
            user_dict = user.to_dict()
            user_dict['threads'] = []
            for thread in user.threads:
                thread_dict = thread.to_dict()
                thread_dict['messages'] = [message.to_dict() for message in thread.messages]
                user_dict['threads'].append(thread_dict)
            users_list.append(user_dict)

        return jsonify(users_list), 200
