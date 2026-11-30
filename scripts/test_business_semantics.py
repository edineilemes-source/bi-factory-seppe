"""Testes: modelos semânticos candidatos não podem confundir IDs com medidas."""
from pathlib import Path
import sys
import unittest
import hashlib
import tempfile
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bi_business_semantics as semantics
import bi_factory_projects as projects
import bi_knowledge_library as library
import bi_knowledge_memory as memory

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



class PersistedSemanticCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="bi-semantic-")
        self.old=projects.DIR,projects.REGISTRY
        projects.DIR=Path(self.temp.name)
        projects.REGISTRY=projects.DIR/"projects.json"
        self.pid=projects.LEGACY_ID
        content=b"%PDF-1.5\n%%EOF"
        digest=hashlib.sha256(content).hexdigest()
        self.doc={"id":str(uuid4()),"sha256":digest,
                  "title":"Manual de despesa publica",
                  "source_url":"https://www.gov.br/manual.pdf",
                  "type":"document"}
        root=projects.DIR/self.pid/"originals"
        root.mkdir(parents=True)
        (root/(digest+".pdf")).write_bytes(content)
        projects._write(projects.DIR/self.pid/"knowledge.json",[self.doc])
        self.evidence=[{
            "document_id":self.doc["id"],"sha256":digest,
            "title":self.doc["title"],"page":12,
            "excerpt":"O empenho constitui etapa de execução de despesas públicas.",
            "source_url":self.doc["source_url"]}]

    def tearDown(self):
        projects.DIR,projects.REGISTRY=self.old
        self.temp.cleanup()

    def _ai(self,payload):
        return {"ai_enabled":True,"status":"Rascunho produzido pela IA",
                "evidence":self.evidence,
                "interpretation":{
                    "explicacao":"O empenho corresponde a uma etapa formal da despesa pública "
                                 "a ser interpretada conforme o documento indicado.",
                    "referencias":[1],"tipo_sugerido":"indefinido",
                    "formula_sugerida":"","lacunas":"Conferir detalhes na norma."}}

    def test_llm_unconfigured_never_fakes_learning(self):
        with patch.dict("os.environ",{"BI_KNOWLEDGE_OLLAMA_MODEL":""}):
            result=semantics.learn_concepts({"project_id":self.pid})
        self.assertEqual(result["status"],"model_not_configured")
        self.assertEqual(result["catalog"]["concepts"],[])
        self.assertFalse(semantics._catalog_path(self.pid).exists())

    def test_draft_approval_persists_between_queries(self):
        with patch.dict("os.environ",{"BI_KNOWLEDGE_OLLAMA_MODEL":"mock"}):
            with patch.object(library,"interpret_for_model",side_effect=self._ai) as generate:
                built=memory.index_project({"project_id":self.pid,
                    "learn_semantics":True,"max_concepts":1})
        self.assertEqual(built["created"],["empenho"])
        self.assertEqual(generate.call_count,1)
        self.assertEqual(built["catalog"]["drafts"],1)
        self.assertIsNone(semantics.get_approved(self.pid,"empenho"))
        with self.assertRaisesRegex(ValueError,"Aprovação explícita"):
            semantics.approve_concept({"project_id":self.pid,
                                      "concept":"empenho","confirmed":False})
        accepted=memory.index_project({"project_id":self.pid,
                         "approve_concept":"empenho","confirmed":True})
        self.assertTrue(accepted["approved"])
        record=semantics.get_approved(self.pid,"empenho")
        self.assertIn("etapa formal",record["definition"])
        self.assertEqual(record["evidence"][0]["page"],12)
        self.assertEqual(semantics.list_catalog(self.pid)["approved"],1)
        # Na Modelagem, o papel de ID continua sendo hipótese independente.
        item=memory.resolve_context({"project_id":self.pid,
                         "terms":["numero_empenho"]})["terms"][0]
        self.assertEqual(item["semantic_suggestion"]["aggregation"],"não somar")
        self.assertEqual(item["business_concept"]["definition"],record["definition"])
        question=memory.ask_question({"project_id":self.pid,
                                      "question":"O que é empenho?"})
        self.assertEqual(question["answer_type"],"approved_concept")
        self.assertEqual(question["answer"],record["definition"])
        self.assertEqual(question["evidence"][0]["page"],12)

    def test_deleted_source_invalidates_approved_concept(self):
        with patch.dict("os.environ",{"BI_KNOWLEDGE_OLLAMA_MODEL":"mock"}):
            with patch.object(library,"interpret_for_model",side_effect=self._ai):
                semantics.learn_concepts({"project_id":self.pid,"max_concepts":1})
        semantics.approve_concept({"project_id":self.pid,
                                  "concept":"empenho","confirmed":True})
        library.delete_document(self.pid,self.doc["id"])
        self.assertIsNone(semantics.get_approved(self.pid,"empenho"))
        self.assertEqual(semantics.list_catalog(self.pid)["approved"],0)
        library.restore_document(self.pid,self.doc["id"])
        self.assertIsNotNone(semantics.get_approved(self.pid,"empenho"))

    def test_invalid_ai_citation_does_not_create_definition(self):
        bad=self._ai({})
        bad["interpretation"]["referencias"]=[99]
        with patch.dict("os.environ",{"BI_KNOWLEDGE_OLLAMA_MODEL":"mock"}):
            with patch.object(library,"interpret_for_model",return_value=bad):
                output=semantics.learn_concepts({"project_id":self.pid,"max_concepts":1})
        self.assertEqual(output["created"],[])
        self.assertEqual(output["catalog"]["concepts"],[])


if __name__=="__main__":
    unittest.main(verbosity=2)
