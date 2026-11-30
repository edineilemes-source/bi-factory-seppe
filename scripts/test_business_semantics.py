"""Testes: modelos semânticos candidatos não podem confundir IDs com medidas."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bi_business_semantics as semantics

class BusinessSemanticsTests(unittest.TestCase):
    def test_empenho_id_is_not_additive(self):
        for term in ("numero_empenho","numEmpenho","codigo empenho","id_empenho"):
            item=semantics.classify_field(term)
            self.assertEqual(item["concept"],"empenho")
            self.assertEqual(item["role_suggestion"],"identificador_transacional_candidato")
            self.assertEqual(item["aggregation"],"não somar")
            self.assertTrue(item["requires_review"])
            self.assertIn("não extraída dos PDFs",item["source"])

    def test_amount_date_and_liquidation(self):
        amount=semantics.classify_field("valor_empenhado")
        self.assertEqual(amount["role_suggestion"],"medida_monetaria_candidata")
        self.assertIn("grão",amount["aggregation"])
        self.assertIn("dupla contagem",amount["recommendation"])
        date=semantics.classify_field("data_liquidacao")
        self.assertEqual(date["concept"],"liquidacao")
        self.assertEqual(date["role_suggestion"],"data_dimensional_candidata")
        self.assertEqual(date["aggregation"],"não somar")
        liquid_id=semantics.classify_field("numero_liquidacao")
        self.assertEqual(liquid_id["role_suggestion"],"identificador_transacional_candidato")

    def test_capag_is_not_naively_calculated(self):
        entry=semantics.classify_field("CAPAG")
        self.assertEqual(entry["role_suggestion"],"indicador_composto_candidato")
        self.assertIn("não calcular",entry["recommendation"])
        self.assertTrue(entry["requires_review"])

    def test_unknown_no_fabricated_concept(self):
        entry=semantics.classify_field("campo_sem_documentacao")
        self.assertIsNone(entry["concept"])
        self.assertEqual(entry["role_suggestion"],"indefinido")
        self.assertEqual(entry["status"],"hipotese_nao_validada")

if __name__=="__main__":
    unittest.main(verbosity=2)
