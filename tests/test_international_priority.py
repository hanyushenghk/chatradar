"""AC-25. Fictional localized cues, guardrails, ordinal and clause boundaries."""
import unittest
import priority


class InternationalPriority(unittest.TestCase):
    def assert_cases(self, expected, *lines):
        for line in lines:
            with self.subTest(line=line):
                self.assertEqual(priority.classify(line), expected)

    def test_leads(self):
        self.assert_cases(["商机"], "Busco un proveedor.", "Procuro uma agência.", "Je cherche un fournisseur.",
                          "Wir suchen einen Entwickler.", "Estoy dispuesto a pagar 40 €.", "Pagaria R$ 150.",
                          "Je suis prêt à payer 35 €.", "Ich würde 50 € bezahlen.", "Ich möchte kaufen.")

    def test_quotes(self):
        self.assert_cases(["报价"], "¿Cuánto cuesta?", "Cotización", "Qual o preço?", "Preciso de um orçamento.",
                          "Quel est le prix unitaire ?", "Envoyez un devis.", "Bitte ein Angebot.", "Stückpreis")

    def test_payment_including_outstanding(self):
        self.assert_cases(["付款"], "Pago recibido", "Factura no pagada", "Pagamento de R$ 250,80 recebido.",
                          "Transferência bancária", "Paiement en attente", "Virement effectué", "Rechnung bezahlt",
                          "Die Überweisung fehlt.", "Zahlung erhalten", "Noch nicht bezahlt.")

    def test_deadline(self):
        self.assert_cases(["截止日期"], "Fecha límite 25/12/2026", "Entrega antes del viernes", "Hasta el 24",
                          "Prazo final", "Enviar até amanhã", "À remettre avant le 25/12", "D’ici vendredi",
                          "Date limite", "Abgabefrist", "Abgabe bis zum Freitag", "Spätestens morgen")

    def test_reply(self):
        self.assert_cases(["需回复"], "¿Puedes confirmar?", "Por favor responde", "Aguardo sua resposta.",
                          "Pode confirmar?", "Pouvez-vous me répondre?", "Merci de confirmer",
                          "Bitte antworten", "Können Sie bestätigen?", "Bitte um Rückmeldung")

    def test_punctuation(self):
        self.assert_cases(["需回复"], "Por favor, responde.", "Responda, por favor.")
        self.assert_cases(["付款", "需回复"], "Confirme o pagamento, por favor.", "Por favor, confirma el pago.")
        self.assert_cases([], "Por favor, no responda.", "Não confirme, por favor.")

    def test_declined_or_unnecessary(self):
        self.assert_cases([], "No busco proveedor", "No estoy dispuesto a pagar 50 €", "Sin presupuesto",
                          "No se requiere pago", "No hay fecha límite", "No hace falta responder.",
                          "Não procuro um fornecedor", "Sem orçamento", "Não precisamos de pagamento",
                          "Sem prazo", "Não precisa responder", "Je ne suis pas prêt à payer 40 €",
                          "Pas de devis", "Aucun paiement requis", "Pas de date limite", "Merci de ne pas répondre",
                          "Wir suchen keinen Entwickler", "Kein Angebot nötig", "Keine Zahlung erforderlich",
                          "Keine Frist", "Bitte nicht antworten.")

    def test_everyday_conversation(self):
        self.assert_cases([], "Busco mis llaves.", "Hasta mañana!", "Até amanhã!",
                          "Je cherche mon chat", "Un grand prix de course", "Bis morgen!", "Bitte Tee", "I am the payee.",
                          "the important spokesperson", "Todos listos", "Mañana es viernes.")

    def test_clauses_and_priority_order(self):
        self.assert_cases(["报价", "截止日期", "需回复"],
                          "¿Puedes confirmar el precio antes del viernes?",
                          "Pode confirmar o orçamento até sexta-feira?",
                          "Merci de confirmer le devis avant vendredi.",
                          "Bitte bestätigen Sie den Preis bis Freitag.")
        self.assert_cases(["付款", "截止日期", "需回复"],
                          "¿Pueden confirmar la transferencia antes del viernes?",
                          "Pode confirmar o pagamento até sexta-feira?",
                          "Pouvez-vous confirmer le paiement avant vendredi ?",
                          "Bestätigen Sie bitte die Zahlung bis Freitag.")
        self.assert_cases(["付款"], "No se requiere pago, pero hay una factura pendiente.")
        self.assert_cases(["报价"], "Kein Angebot nötig, aber Preis auf Anfrage.")
        self.assert_cases(["商机", "报价", "付款", "截止日期", "需回复"],
                          "Busco un proveedor. Bitte bestätigen Sie den Preis bis Freitag. Paiement reçu.")

    def test_long_input_keeps_last_cue(self):
        self.assert_cases(["付款"], "a" * 32000 + " paiement reçu")


if __name__ == "__main__":
    unittest.main()
