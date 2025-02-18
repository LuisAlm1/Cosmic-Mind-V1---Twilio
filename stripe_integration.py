import stripe
import stripe.error
import os
from datetime import datetime
from dotenv import load_dotenv
import asyncio
import json
from database import get_session, Payment, User, UserStatus
from sqlalchemy import select, update, create_engine
from decimal import Decimal
from flask import session

# Cargar las variables de entorno desde un archivo .env
load_dotenv()

# Configurar la clave secreta de Stripe
STRIPE_API_KEY = os.getenv("STRIPE_SECRET_KEY")
stripe.api_key = STRIPE_API_KEY
from sqlalchemy import create_engine

#Crear el engine para las consultas
engine = create_engine(f'postgresql+psycopg2://{os.getenv("DB_USER")}:{os.getenv("DB_PASSWORD")}\
@{os.getenv("DB_HOST")}:{os.getenv("DB_PORT")}/{os.getenv("DB_NAME")}')


import stripe
import asyncio
from decimal import Decimal
from sqlalchemy.future import select
from your_database_module import get_session  # Asegúrate de importar tu sesión de base de datos
from your_models import User, Payment, UserStatus  # Asegúrate de importar los modelos adecuados

stripe.api_key = "tu_clave_secreta_de_stripe"

async def create_payment_link(
    amount,
    currency,
    description,
    to_number,
    metadata=None
):
    """
    Crea un enlace de pago en Stripe y registra el pago como pendiente en la base de datos.

    :param amount: Monto en la unidad estándar de la moneda (e.g., 870.50 para $870.50).
    :param currency: Código de la moneda (e.g., "mxn", "usd").
    :param description: Breve descripción del producto o servicio.
    :param to_number: Número de teléfono del usuario (e.g., "whatsapp:+5215587974252").
    :param metadata: Diccionario opcional para adjuntar como metadatos al enlace de pago en Stripe.

    :return: dict con:
        - "status": "success" o "failed".
        - "payment_link_id": ID del enlace de pago en Stripe (si es exitoso).
        - "url": URL del enlace de pago (si es exitoso).
        - "error": Mensaje de error (si falla).
    """
    try:
        # Validar y convertir el monto a centavos
        if not isinstance(amount, (float, int, Decimal)):
            raise ValueError("El monto debe ser un número válido (float, int o Decimal).")

        amount_in_cents = int(Decimal(amount) * 100)
        if amount_in_cents <= 0:
            raise ValueError("El monto debe ser mayor a cero.")

        # 1) Encontrar o crear el usuario por el número de teléfono
        async with get_session() as session:
            result = await session.execute(
                select(User).where(User.phone_number == to_number)
            )
            user = result.scalars().first()

            if not user:
                # Crear un nuevo usuario con estado predeterminado LEAD
                user = User(phone_number=to_number, status=UserStatus.LEAD)
                session.add(user)
                await session.commit()  # Generar user.id

            user_id = user.id

        # 2) Crear el precio y el enlace de pago en segundo plano
        price = await asyncio.to_thread(
            stripe.Price.create,
            unit_amount=amount_in_cents,    # Usar el monto en centavos
            currency=currency,
            product_data={"name": description},
        )

        payment_link = await asyncio.to_thread(
            stripe.PaymentLink.create,
            line_items=[{"price": price.id, "quantity": 1}],
            metadata=metadata or {},
            after_completion={
                "type": "redirect",
                "redirect": {
                    "url": "https://calaita.mx/pago/exito"
                }
            },
            cancel_url="https://calaita.mx/pago/cancelado"
        )

        link_id = payment_link.id
        link_url = payment_link.url

        # 3) Insertar un registro de pago con estado "pending" en la base de datos
        async with get_session() as session:
            new_payment = Payment(
                user_id=user_id,
                payment_method="stripe_link",
                payment_id=link_id,      # Almacenar el ID del enlace de pago
                payment_description=description,
                payment_proof=link_url,  # Opcional: almacenar el enlace para referencias
                amount=amount_in_cents,  # Guardar el monto en centavos
                status="pending"
            )
            session.add(new_payment)
            await session.commit()

        return {
            "status": "success",
            "payment_link_id": link_id,
            "url": link_url
        }

    except stripe.error.StripeError as e:
        return {"status": "failed", "error": str(e)}
    except Exception as ex:
        return {"status": "failed", "error": str(ex)}


    
#consulta en base de datos y confirmacion a traves de stripe mismos status
def consulta_pago_postgres(payment_id):
    #Consultar el estado de pago en la base de datos
    consulta= select(Payment).where(Payment.payment_id == payment_id)

    #Utilizar el engine para realizar la consulta
    with engine.connect() as connection:
        resultado= connection.execute(consulta)
        objeto_pago= resultado.fetchone()

    return objeto_pago

#Consultar el estado de pago en stripe
def consulta_pago_stripe(plink):
    #Guardar en variables los datos por defecto para ultimo cargo, pagado y devolucion
    datos= {'pago': {},
            'ultimo_cargo' : {},
            'payment_link': {},
            'pagado': False,
            'devolucion' : False,
            'esatus_pago': "No status",
            'error': False,
            'mensaje_error': ""}
    
    try:
        #Obtener la informacion de la ultima sesion de stripe asociada al payment link
        payment_link= stripe.checkout.Session.list(payment_link= plink)
        payment_link= payment_link["data"]
        ultima_sesion= payment_link[-1]

        #Guardar la informaicon de pago de stripe en una variable
        pago = stripe.PaymentIntent.retrieve(ultima_sesion["payment_intent"])

        #Si el estatus de la variable pago es succeded consultar el estatus del ultimo cargo
        if pago["status"] == "succeeded":
            ultimo_cargo = stripe.Charge.retrieve(pago["latest_charge"])

            #Actualizar las variables de pagado y devolucion
            pagado= ultimo_cargo["paid"]
            devolucion = ultimo_cargo["refunded"]

            #Devolver un diccionario con los datos del ultimo cargo
            datos.update({
                "pago": pago,
                "ultimo_cargo": ultimo_cargo,
                "pagado": pagado,
                "devolucion": devolucion,
                'esatus_pago': pago["status"]
            })
        
        return datos

    except stripe.error.StripeError as e:
        print(f"Error retrieving payment link: {e}")
        #Actualizar los datos con el error
        datos.update({
            "error": True,
            "mensaje_error": str(e)
        })
        #Devolver el conjunto de datos al usuario
        return datos

def confirm_payment(payment_id, to_number):
    """
    Confirma el pago
    """
    try:
        #Realizar la consulta en base de datos para obtener el objeto de pago
        pago_posgres= consulta_pago_postgres(payment_id)

        #Utilizando el objeto de pago y su id consultamos en stripe el estatus actual de pago
        payment_confirmation= "No existe registro del pago en nuestro sistema."
        if pago_posgres is None:
            return {"status": 'failed', "payment_confirmation": payment_confirmation}
        else:
            id= pago_posgres[3]
        pago_stripe= consulta_pago_stripe(id)

        #Si el estatus de pagado en pago stripe es verdadero y el estatus de devolucion es falso actualizar el estatus y payment confirmation
        if pago_stripe["pagado"] == True and pago_stripe["devolucion"] == False:
            estatus= "success"
            estatus_posgres= "paid"
            payment_confirmation = "Pago confirmado"
        
        #Si el estatus de devolucion es verdadero actualizar el estatus y payment confirmation
        elif pago_stripe["devolucion"] == True:
            estatus= "refunded"
            estatus_posgres= "refunded"
            payment_confirmation = "Pago reembolsado"

        #Actualizar el estatus de pago en postgres si son diferentes
        if pago_posgres[8] != estatus_posgres:
            consulta= update(Payment).where(Payment.payment_id == payment_id).values(status=estatus_posgres)

            #Utilizar el engine para realizar la consulta
            with engine.connect() as connection:
                resultado= connection.execute(consulta)
                connection.commit()
            #Agregar mensaje a todas las partes para enterado de cambio en el estatus de pago

        #Devolver un mensaje de problema con el pago en cualquier otro escenario
        else:
            print(f"Problema con el pago: id: {payment_id}, estatus posgres {estatus_posgres}, estatus_stripe {pago_stripe['estatus_pago']}")
            estatus= "failed"
            payment_confirmation = "Existe un problema para verificar tu pago, se ha notificado al equipo de sistemas para su revision, recibiras mas informacion por este medio"

        print(estatus, payment_confirmation)
        return {"status": estatus, "payment_confirmation": payment_confirmation}
    

    except stripe.error.StripeError as e:
        print(f"Error retrieving payment link: {e}")
        return {"status": "failed", "error": str(e)}


                
def retrieve_payment_link(payment_link_id):
    """
    Recupera un enlace de pago en Stripe por su ID.
    :param payment_link_id: ID del enlace de pago.
    :return: Detalles del enlace de pago o un error.
    """
    try:
        payment_link = stripe.PaymentLink.retrieve(payment_link_id)
        return {"status": "success", "payment_link": payment_link}
    except stripe.error.StripeError as e:
        print(f"Error retrieving payment link: {e}")
        return {"status": "failed", "error": str(e)}

def list_payments_by_metadata(user_id):
    """
    Lista los pagos realizados por un usuario, basándose en metadatos.
    :param user_id: ID del usuario.
    :return: Lista de pagos o un error.
    """
    try:
        payments = stripe.PaymentIntent.list(
            limit=100,
            metadata={"user_id": user_id}
        )
        return {"status": "success", "payments": payments.data}
    except stripe.error.StripeError as e:
        print(f"Error listing payments: {e}")
        return {"status": "failed", "error": str(e)}

def create_payment_intent(amount, currency, description, metadata=None):
    """
    Crea un PaymentIntent en Stripe.
    :param amount: Monto en la moneda mínima (e.g., pesos).
    :param currency: Moneda del pago.
    :param description: Descripción del pago.
    :param metadata: Metadatos adicionales (opcional).
    :return: Detalles del PaymentIntent o un error.
    """
    try:
        payment_intent = stripe.PaymentIntent.create(
            amount=int(amount),
            currency=currency,
            description=description,
            metadata=metadata,
        )
        return {"status": "success", "payment_intent": payment_intent}
    except stripe.error.StripeError as e:
        print(f"Error creating payment intent: {e}")
        return {"status": "failed", "error": str(e)}

def retrieve_payment_intent(payment_intent_id):
    """
    Recupera un PaymentIntent en Stripe por su ID.
    :param payment_intent_id: ID del PaymentIntent.
    :return: Detalles del PaymentIntent o un error.
    """
    try:
        payment_intent = stripe.PaymentIntent.retrieve(payment_intent_id)
        return {"status": "success", "payment_intent": payment_intent}
    except stripe.error.StripeError as e:
        print(f"Error retrieving payment intent: {e}")
        return {"status": "failed", "error": str(e)}

def refund_payment(payment_intent_id, amount=None):
    """
    Genera un reembolso de un pago en Stripe.
    :param payment_intent_id: ID del PaymentIntent a reembolsar.
    :param amount: Monto a reembolsar en la moneda mínima (opcional).
    :return: Detalles del reembolso o un error.
    """
    try:
        refund = stripe.Refund.create(
            payment_intent=payment_intent_id,
            amount=int(amount) if amount else None,
        )
        return {"status": "success", "refund": refund}
    except stripe.error.StripeError as e:
        print(f"Error creating refund: {e}")
        return {"status": "failed", "error": str(e)}
