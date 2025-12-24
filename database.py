import os
import asyncio
import logging
from enum import Enum as PyEnum
from contextlib import asynccontextmanager
from datetime import datetime

from dotenv import load_dotenv
from sqlalchemy import (
    Column,
    String,
    Integer,
    Text,
    TIMESTAMP,
    Boolean,
    ForeignKey,
    func,
    DateTime,
    Enum as SqlEnum,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSON
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
import asyncpg
from quart import Blueprint, jsonify, request
from sqlalchemy.future import select




# Configuración de logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# Cargar variables de entorno desde el archivo .env
# Usar ruta relativa al directorio actual
import pathlib
_current_dir = pathlib.Path(__file__).parent
load_dotenv(dotenv_path=_current_dir / ".env")

# Información de conexión a la base de datos con validación
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")

missing_vars = [var for var in ["DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT"] if not os.getenv(var)]
if missing_vars:
    logger.error(f"Faltan las siguientes variables de entorno: {', '.join(missing_vars)}")
    raise EnvironmentError(f"Faltan las siguientes variables de entorno: {', '.join(missing_vars)}")

# Declarative base de SQLAlchemy
Base = declarative_base()

# Definimos un Enum para los estados de los clientes
class UserStatus(PyEnum):
    LEAD = "LEAD"
    INTERESTED = "INTERESTED"
    PAID_CUSTOMER = "PAID_CUSTOMER"

# Definición de modelos
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    phone_number = Column(String, unique=True, nullable=False)
    email = Column(String, unique=True, nullable=True)  # Opcional
    name = Column(String, nullable=True)  # Opcional
    created_at = Column(DateTime, default=datetime.utcnow)
    status = Column(SqlEnum(UserStatus, name="userstatus", create_type=False),
                    default=UserStatus.LEAD,
                    nullable=False)

    # Relaciones
    conversations = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="user", cascade="all, delete-orphan")

    # Método to_dict para User
    def to_dict(self):
        return {
            "id": self.id,
            "phone_number": self.phone_number,
            "email": self.email,
            "name": self.name,
            "created_at": self.created_at.isoformat(),
            "status": self.status.value  # Si status es un enum
        }

class Assistant(Base):
    __tablename__ = 'assistants'

    id = Column(Integer, primary_key=True, autoincrement=True)
    assistant_id = Column(String, unique=True, nullable=False)
    assistant_name = Column(String, nullable=False)

    # Relaciones
    # Comentado: no hay tabla conversations que tenga FK a assistants
    # threads = relationship("Conversation", back_populates="assistant", cascade="all, delete-orphan")
    
    # Agrega este método
    def to_dict(self):
        return {
            'id': self.id,
            'assistant_id': self.assistant_id,
            'assistant_name': self.assistant_name,
        }

class Conversation(Base):
    __tablename__ = "conversations"
    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(String, unique=True, nullable=False)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    phone_number = Column(String, nullable=True)
    is_deleted = Column(Boolean, default=False, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    openai_metadata = Column(JSON, nullable=True)  # Para almacenar openai_conversation_id y otros datos

    # Relaciones
    user = relationship("User", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")
    images = relationship("Image", back_populates="conversation", cascade="all, delete-orphan")

    # Agrega este método
    def to_dict(self):
        return {
            'id': self.id,
            'conversation_id': self.conversation_id,
            'user_id': self.user_id,
            'phone_number': self.phone_number,
            'is_deleted': self.is_deleted,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }

# Mantener Thread como alias para compatibilidad temporal
Thread = Conversation

class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    message_id = Column(String, unique=True, nullable=False)
    conversation_id = Column(Integer, ForeignKey('conversations.id'), nullable=False)
    message_content = Column(Text, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    processed = Column(Boolean, default=False, nullable=False)
    media_url = Column(String, nullable=True)  # URL multimedia opcional

    # Relaciones
    conversation = relationship("Conversation", back_populates="messages")

    # Propiedades para compatibilidad
    @property
    def thread_id(self):
        return self.conversation_id

    @property
    def thread(self):
        return self.conversation

    # Agrega este método
    def to_dict(self):
        return {
            'id': self.id,
            'message_id': self.message_id,
            'conversation_id': self.conversation_id,
            'thread_id': self.conversation_id,  # Para compatibilidad
            'message_content': self.message_content,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'processed': self.processed,
            'media_url': self.media_url,
        }

class Image(Base):
    __tablename__ = "images"

    id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(Integer, ForeignKey('conversations.id'), nullable=False)
    message_id = Column(String, nullable=False)
    image_url = Column(String, nullable=False)
    analysis_result = Column(Text, nullable=True)

    # Relaciones
    conversation = relationship("Conversation", back_populates="images")

    # Propiedades para compatibilidad
    @property
    def thread_id(self):
        return self.conversation_id

    @property
    def thread(self):
        return self.conversation

    # Agrega este método
    def to_dict(self):
        return {
            'id': self.id,
            'conversation_id': self.conversation_id,
            'thread_id': self.conversation_id,  # Para compatibilidad
            'message_id': self.message_id,
            'image_url': self.image_url,
            'analysis_result': self.analysis_result,
        }

class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    payment_method = Column(String, nullable=False)
    payment_id = Column(String, nullable=True)
    payment_description = Column(String, nullable=True)
    payment_proof = Column(String, nullable=True)
    amount = Column(Integer, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), nullable=False)
    status = Column(String, default='pending')  # Nueva columna para el estado del pago

    # Relaciones
    user = relationship("User", back_populates="payments")

    # Agrega este método
    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'payment_method': self.payment_method,
            'payment_id': self.payment_id,
            'payment_description': self.payment_description,
            'payment_proof': self.payment_proof,
            'amount': self.amount,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'status': self.status  # Incluir el estado en la representación de dict
        }

class Lead(Base):
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, autoincrement=True)
    nombre_negocio = Column(String, nullable=False)
    tipo_negocio = Column(String, default="Sin especificar")
    descripcion = Column(Text, nullable=True)
    telefono = Column(String, nullable=False)
    email = Column(String, nullable=True)
    fecha_creacion = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'nombre_negocio': self.nombre_negocio,
            'tipo_negocio': self.tipo_negocio,
            'descripcion': self.descripcion,
            'telefono': self.telefono,
            'email': self.email,
            'fecha_creacion': self.fecha_creacion.isoformat() if self.fecha_creacion else None
        }

class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    email = Column(String, nullable=True)
    address = Column(String, nullable=True)
    medical_history = Column(Text, nullable=True)  # JSON stored as text
    date_created = Column(DateTime, default=datetime.utcnow)

    # Relaciones
    appointments = relationship("Appointment", back_populates="patient", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'phone': self.phone,
            'email': self.email,
            'address': self.address,
            'medical_history': self.medical_history,
            'date_created': self.date_created.isoformat() if self.date_created else None
        }

class Staff(Base):
    __tablename__ = "staff"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    role = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    email = Column(String, nullable=True)
    schedule = Column(Text, nullable=True)  # JSON stored as text
    date_created = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'role': self.role,
            'phone': self.phone,
            'email': self.email,
            'schedule': self.schedule,
            'date_created': self.date_created.isoformat() if self.date_created else None
        }

class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey('patients.id'), nullable=False)
    staff_id = Column(Integer, ForeignKey('staff.id'), nullable=True)
    appointment_datetime = Column(DateTime, nullable=False)
    status = Column(String, default="scheduled")
    notes = Column(Text, nullable=True)
    date_created = Column(DateTime, default=datetime.utcnow)

    # Relaciones
    patient = relationship("Patient", back_populates="appointments")
    staff = relationship("Staff")

    def to_dict(self):
        return {
            'id': self.id,
            'patient_id': self.patient_id,
            'staff_id': self.staff_id,
            'appointment_datetime': self.appointment_datetime.isoformat() if self.appointment_datetime else None,
            'status': self.status,
            'notes': self.notes,
            'date_created': self.date_created.isoformat() if self.date_created else None
        }

class Inventory(Base):
    __tablename__ = "inventory"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False, unique=True)
    quantity = Column(Integer, nullable=False, default=0)
    threshold = Column(Integer, nullable=False, default=10)
    date_created = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'quantity': self.quantity,
            'threshold': self.threshold,
            'date_created': self.date_created.isoformat() if self.date_created else None
        }

class Financial(Base):
    __tablename__ = "financials"

    id = Column(Integer, primary_key=True, autoincrement=True)
    transaction_type = Column(String, nullable=False)  # income/expense
    amount = Column(Integer, nullable=False)
    description = Column(Text, nullable=True)
    date_created = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'transaction_type': self.transaction_type,
            'amount': self.amount,
            'description': self.description,
            'date_created': self.date_created.isoformat() if self.date_created else None
        }

class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_phone = Column(String, nullable=True)
    rating = Column(Integer, nullable=True)
    comments = Column(Text, nullable=True)
    date_created = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'user_phone': self.user_phone,
            'rating': self.rating,
            'comments': self.comments,
            'date_created': self.date_created.isoformat() if self.date_created else None
        }

class Tour(Base):
    __tablename__ = "tours"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    location = Column(String, nullable=True)
    date = Column(DateTime, nullable=True)
    data = Column(Text, nullable=True)  # JSON stored as text
    date_created = Column(DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'description': self.description,
            'location': self.location,
            'date': self.date.isoformat() if self.date else None,
            'data': self.data,
            'date_created': self.date_created.isoformat() if self.date_created else None
        }
    
# Función para obtener una sesión asincrónica
@asynccontextmanager
async def get_session() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except (SQLAlchemyError, asyncpg.exceptions.InterfaceError) as e:
            if "connection is closed" in str(e):
                logger.error("Conexión cerrada detectada, reintentando...")
                await session.rollback()  # Rollback de la sesión
            logger.error(f"Error en la sesión de la base de datos: {e}")
            raise

# Configuración de la base de datos y la sesión asincrónica
DATABASE_URL = f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
print(f"DATABASE_URL: {DATABASE_URL}")
engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    future=True,
    pool_pre_ping=True  # Verifica la validez de la conexión antes de usarla
)
AsyncSessionLocal = sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)

# Función para crear las tablas si no existen
async def create_tables():
    try:
        async with engine.begin() as conn:
            # Primero, verificar y crear el tipo enum si no existe
            await conn.execute(text("""
                DO $$ BEGIN
                    CREATE TYPE userstatus AS ENUM ('LEAD', 'INTERESTED', 'PAID_CUSTOMER');
                EXCEPTION
                    WHEN duplicate_object THEN null;
                END $$;
            """))

            # Luego crear todas las tablas
            await conn.run_sync(Base.metadata.create_all)
        logger.info(f"Tablas creadas exitosamente en '{DB_NAME}'.")
    except SQLAlchemyError as e:
        logger.error(f"Error al crear las tablas: {e}")
        raise

# Función para agregar un nuevo usuario
async def add_user(phone_number: str, email: str = None, name: str = None) -> None:
    """Agregar un nuevo usuario, permitiendo email y nombre opcionales."""
    async with get_session() as session:
        new_user = User(
            phone_number=phone_number,
            email=email,
            name=name,
            status=UserStatus.LEAD
        )
        logger.debug(f"Creando nuevo usuario con status: {new_user.status.value}")
        session.add(new_user)
        try:
            await session.commit()
            logger.info(f"Usuario agregado exitosamente: {phone_number}")
        except IntegrityError:
            await session.rollback()
            logger.warning(f"El número de teléfono ya existe: {phone_number}")
            raise ValueError(f"El número de teléfono '{phone_number}' ya está registrado.")
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error al agregar el usuario: {e}")
            raise

# Función para actualizar el estado de un usuario
async def update_user_status(phone_number: str, new_status: str) -> None:
    async with get_session() as session:
        try:
            result = await session.execute(
                select(User).filter_by(phone_number=phone_number)
            )
            user: User = result.scalar_one_or_none()
            if user is None:
                logger.warning(f"Usuario no encontrado: {phone_number}")
                raise ValueError(f"Usuario con número de teléfono '{phone_number}' no encontrado.")

            try:
                user.status = UserStatus[new_status.upper()]
                logger.debug(f"Actualizando status de usuario {phone_number} a: {user.status.value}")
            except KeyError:
                logger.error(f"Estado inválido proporcionado: {new_status}")
                raise ValueError(f"Estado inválido: '{new_status}'. Valores permitidos: {[status.value for status in UserStatus]}")

            session.add(user)
            await session.commit()
            logger.info(f"Estado del usuario '{phone_number}' actualizado a '{user.status.value}'.")
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Error al actualizar el estado del usuario: {e}")
            raise


#_________________________Endpoints


# Crear un Blueprint para las rutas de administración
admin_bp = Blueprint('admin', __name__)

@admin_bp.route('/admin/conversations', methods=['GET'])
async def get_all_messages():
    """
    Endpoint to fetch individual messages with user details and filters.
    """
    try:
        # Extract query parameters
        user_name = request.args.get('user_name', type=str)
        start_date = request.args.get('start_date', type=str)
        end_date = request.args.get('end_date', type=str)

        logger.info(f"Received query parameters: {request.args}")

        async with get_session() as session:
            # Build the base query
            query = (
                select(Message, Conversation, User)
                .join(Conversation, Message.conversation_id == Conversation.id)
                .join(User, Conversation.user_id == User.id)
            )

            # Apply filters
            if user_name:
                query = query.filter(User.name.ilike(f"%{user_name}%"))  # Case-insensitive match
            if start_date:
                start_date_dt = datetime.fromisoformat(start_date)
                query = query.filter(Message.created_at >= start_date_dt)
            if end_date:
                end_date_dt = datetime.fromisoformat(end_date)
                query = query.filter(Message.created_at <= end_date_dt)

            logger.info(f"Executing query: {query}")
            result = await session.execute(query)

            # Fetch results
            messages = result.fetchall()

        logger.info(f"Fetched messages: {len(messages)}")

        # Build the response
        conversations = [
            {
                "conversation_id": message.Conversation.conversation_id,
                "user_name": message.User.name or message.User.phone_number,
                "message_content": message.Message.message_content,
                "created_at": message.Message.created_at.isoformat(),
            }
            for message in messages
        ]

        return jsonify({"messages": conversations})

    except SQLAlchemyError as e:
        logger.error(f"Database error: {e}")
        return jsonify({"error": "Internal server error"}), 500
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return jsonify({"error": "Internal server error"}), 500
