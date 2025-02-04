import unittest
from stripe_integration	import confirm_payment

class TestConfirmPayment(unittest.TestCase):
    def test_confirm_payment(self):
        # Prueba la función confirm_payment con un ID de pago inexistente
        payment_id = "XXXXXXXXXXXXXXXXXXXXXXXXXXX"
        to_number = "0000000000000"  # Número de teléfono ficticio
        result = confirm_payment(payment_id, to_number)
        self.assertDictEqual(result, {"status": "failed", "payment_confirmation": "No existe registro del pago en nuestro sistema."})  # Ajusta según la lógica de tu función

        # Prueba la función confirm_payment con un ID de pago existente
        payment_id = "plink_1Qn6syRxtZkX7Os5euhgMsZa"
        to_number = "0000000000000"  # Número de teléfono ficticio
        result = confirm_payment(payment_id, to_number)
        self.assertIsInstance(result, dict, "Error al generar el resultado.")  # Ajusta según la lógica de tu función

if __name__ == '__main__':
    unittest.main()