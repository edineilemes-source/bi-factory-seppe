"""Regressões offline da memória persistente de documentos na Modelagem."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bi_factory_projects as projects
import bi_knowledge_library as library
import bi_knowledge_memory as memory

class KnowledgeMemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="bi-memory-")
        self.old=projects.DIR,projects.REGISTRY
        projects.DIR=Path(self.temp.name)
        projects.REGISTRY=projects.DIR/"projects.json"
        self.pid=projects.LEGACY_ID
        self.raw=b"%PDF-1.4\n1 0 obj\n<</Type/Catalog>>\nendobj\n%%EOF"
        digest=hashlib.sha256(self.raw).hexdigest()
        self.doc={"id":str(uuid4()),"type":"document","title":"Manual CAPAG 2026",
                  "sha256":digest,"source_url":"https://www.gov.br/manual.pdf",
                  "status":"PDF original armazenado"}
        original=projects.DIR/self.pid/"originals"
        original.mkdir(parents=True)
        (original/(digest+".pdf")).write_bytes(self.raw)
        projects._write(projects.DIR/self.pid/"knowledge.json",[self.doc])

    def tearDown(self):
        projects.DIR,projects.REGISTRY=self.old
        self.temp.cleanup()

    def extractor(self,raw):
        self.assertEqual(raw,self.raw)
        text=("O empenho da despesa antecede a liquidação da despesa. "
              "A liquidação verifica a execução e depois ocorre o pagamento. "
              "A capacidade de pagamento CAPAG utiliza indicadores fiscais e "
              "considera a poupança corrente.")
        return [{"page":7,"text":text}],{
            "page_count":9,"pages_processed":9,"pages_with_text":1,"truncated":False}

    def test_one_action_indexes_and_persists_context(self):
        status=memory.memory_status(self.pid)
        self.assertEqual(status["pdfs_available"],1)
        self.assertEqual(status["indexed_documents"],0)
        self.assertEqual(status["pending_documents"],1)
        with patch.object(library,"extract_pdf",side_effect=self.extractor):
            response=memory.index_project({"project_id":self.pid})
        self.assertEqual(response["indexed_documents"],1)
        self.assertEqual(response["indexed_pages"],1)
        self.assertEqual(response["newly_processed"][0]["pages_with_text"],1)
        self.assertEqual(memory.memory_status(self.pid)["indexed_documents"],1)
        # A camada de Modelagem distingue identificadores de medidas, mas
        # nunca declara uma hipótese técnica como conceito normativo aprovado.
        semantic=memory.resolve_context({"project_id":self.pid,"terms":[
            "numero_empenho","valor_empenhado","data_liquidacao","CAPAG"]})
        roles=[x["semantic_suggestion"]["role_suggestion"] for x in semantic["terms"]]
        self.assertEqual(roles,[
            "identificador_transacional_candidato","medida_monetaria_candidata",
            "data_dimensional_candidata","indicador_composto_candidato"])
        self.assertEqual(semantic["terms"][0]["semantic_suggestion"]["aggregation"],"não somar")
        self.assertTrue(semantic["review_required"])
        # Uma sessão diferente recupera o que foi persistido.
        for name in ["capacidade_de_pagamento","CAPAG",
                     "despesa_empenhada","despesa_liquidada","Poupanca corrente"]:
            answer=memory.resolve_context({"project_id":self.pid,"terms":[name]})
            self.assertTrue(answer["terms"][0]["has_context"],name)
            row=answer["terms"][0]["matches"][0]
            self.assertEqual(row["page"],7)
            self.assertEqual(row["document_id"],self.doc["id"])
            self.assertEqual(row["sha256"],self.doc["sha256"])
            self.assertEqual(row["source_url"],self.doc["source_url"])
        with patch.object(library,"extract_pdf",side_effect=AssertionError("leitura duplicada")):
            again=memory.index_project({"project_id":self.pid})
        self.assertEqual(again["already_processed"],1)
        self.assertEqual(again["newly_processed"],[])

    def test_excluding_pdf_drops_context_without_erasing_index(self):
        with patch.object(library,"extract_pdf",side_effect=self.extractor):
            memory.index_project({"project_id":self.pid})
        library.delete_document(self.pid,self.doc["id"])
        self.assertEqual(memory.memory_status(self.pid)["indexed_documents"],0)
        self.assertFalse(memory.resolve_context({
            "project_id":self.pid,"terms":["CAPAG"]})["terms"][0]["has_context"])
        library.restore_document(self.pid,self.doc["id"])
        self.assertEqual(memory.memory_status(self.pid)["indexed_documents"],1)
        self.assertTrue(memory.resolve_context({
            "project_id":self.pid,"terms":["CAPAG"]})["terms"][0]["has_context"])

    def test_other_project_has_no_access_to_first_projects_memory(self):
        with patch.object(library,"extract_pdf",side_effect=self.extractor):
            memory.index_project({"project_id":self.pid})
        other="prj-test-memory"
        projects._write(projects.REGISTRY,[{"id":other,"name":"Outro projeto",
                                           "theme":"Compras","scope":"Brasil"}])
        other_context=memory.resolve_context({"project_id":other,
                                              "terms":["capacidade de pagamento"]})
        self.assertFalse(other_context["terms"][0]["has_context"])
        self.assertEqual(other_context["indexed_documents"],0)

    def test_questions_find_indexed_concepts_not_just_keywords(self):
        with patch.object(library,"extract_pdf",side_effect=self.extractor):
            memory.index_project({"project_id":self.pid})
        for question in ["O que é CAPAG?","O que é despesa?",
                         "O que é empenho?","Como funciona a liquidação da despesa?"]:
            response=memory.ask_question({
                "project_id":self.pid,"question":question})
            self.assertEqual(response["answer_type"],"excerpt",question)
            self.assertFalse(response["ai_enabled"])
            self.assertTrue(response["evidence"])
            self.assertEqual(response["answer"], response["evidence"][0]["excerpt"])
            self.assertIn(response["answer"], self.extractor(self.raw)[0][0]["text"])
            citation=response["evidence"][0]
            self.assertEqual(citation["document_id"],self.doc["id"])
            self.assertEqual(citation["page"],7)
            self.assertEqual(citation["source_url"],self.doc["source_url"])
        misspelled=memory.ask_question({
            "project_id":self.pid,"question":"O que é papag?"})
        self.assertTrue(misspelled["suggestion"])
        self.assertIn("CAPAG",misspelled["suggestion"])
        self.assertEqual(misspelled["answer_type"],"excerpt")

    def test_questions_never_invent_or_use_deleted_documents(self):
        no_index=memory.ask_question({
            "project_id":self.pid,"question":"O que é CAPAG?"})
        self.assertEqual(no_index["answer_type"],"not_indexed")
        self.assertIsNone(no_index["answer"])
        with patch.object(library,"extract_pdf",side_effect=self.extractor):
            memory.index_project({"project_id":self.pid})
        unknown=memory.ask_question({
            "project_id":self.pid,"question":"O que é computação quântica?"})
        self.assertEqual(unknown["answer_type"],"not_found")
        self.assertIsNone(unknown["answer"])
        library.delete_document(self.pid,self.doc["id"])
        removed=memory.ask_question({
            "project_id":self.pid,"question":"O que é CAPAG?"})
        self.assertEqual(removed["answer_type"],"not_indexed")
        self.assertFalse(removed["evidence"])

    def test_question_uses_same_project_and_validates_input(self):
        with self.assertRaises(ValueError):
            memory.ask_question({"project_id":self.pid,"question":"?"})
        with self.assertRaises(ValueError):
            memory.ask_question({"project_id":self.pid,"question":"a"*241})
        with self.assertRaises(ValueError):
            memory.ask_question({"project_id":self.pid,"question":{}})
        with patch.object(library,"extract_pdf",side_effect=self.extractor):
            memory.index_project({"project_id":self.pid})
        other="prj-question-other"
        projects._write(projects.REGISTRY,[{"id":other,"name":"Outro projeto",
                                            "theme":"Compras","scope":"Brasil"}])
        no_leak=memory.ask_question({
            "project_id":other,"question":"O que é CAPAG?"})
        self.assertEqual(no_leak["answer_type"],"not_indexed")

    def test_documentary_mode_never_calls_ollama(self):
        with patch.object(library,"extract_pdf",side_effect=self.extractor):
            memory.index_project({"project_id":self.pid})
        with patch.object(library,"interpret_for_model",side_effect=AssertionError("IA chamada")):
            result=memory.ask_question({"project_id":self.pid,"question":"O que é CAPAG?","mode":"documentary"})
            self.assertEqual(result["mode"],"documentary")
            self.assertEqual(result["answer_type"],"excerpt")
            self.assertFalse(result["ai_enabled"])
            self.assertEqual(result["answer"],result["evidence"][0]["excerpt"])
            self.assertEqual(result["evidence"][0]["sha256"],self.doc["sha256"])
            self.assertEqual(result["evidence"][0]["page"],7)
            self.assertTrue(result["review_required"])
            missing=memory.ask_question({"project_id":self.pid,"question":"computação quântica","mode":"documentary"})
            self.assertEqual(missing["mode"],"documentary")
            self.assertEqual(missing["answer_type"],"not_found")
            library.delete_document(self.pid,self.doc["id"])
            removed=memory.ask_question({"project_id":self.pid,"question":"CAPAG","mode":"documentary"})
            self.assertEqual(removed["mode"],"documentary")
            self.assertEqual(removed["answer_type"],"not_indexed")
            self.assertEqual(removed["evidence"],[])
        with self.assertRaises(ValueError):
            memory.ask_question({"project_id":self.pid,"question":"CAPAG","mode":"invalid"})

    def test_invalid_requests_are_rejected(self):
        for payload in [
            {"project_id":self.pid,"max_files":0},
            {"project_id":self.pid,"max_files":31},
            {"project_id":self.pid,"max_files":"5"},
            {"project_id":self.pid,"force":"true"},
        ]:
            with self.assertRaises(ValueError):
                memory.index_project(payload)
        with self.assertRaises(ValueError):
            memory.resolve_context({"project_id":self.pid,"terms":["x"]*31})
        with self.assertRaises(ValueError):
            memory.resolve_context({"project_id":self.pid,"terms":[{"bad":True}]})

    def test_generic_document_filter_and_no_generation(self):
        with patch.object(library,"extract_pdf",side_effect=self.extractor):
            memory.index_project({"project_id":self.pid})
        with patch.object(library,"interpret_for_model",side_effect=AssertionError("IA chamada")):
            result=memory.ask_question({"project_id":self.pid,"question":"indicadores fiscais","document_id":self.doc["id"],"mode":"interpret"})
            self.assertEqual(result["answer_type"],"excerpt")
            self.assertFalse(result["ai_enabled"])
            self.assertEqual(result["evidence"][0]["document_id"],self.doc["id"])
            with self.assertRaises(ValueError):
                memory.ask_question({"project_id":self.pid,"question":"indicadores","document_id":str(uuid4())})



# End-to-end tabular intake regression (synthetic data, isolated storage).
class TabularFlowTests(unittest.TestCase):
    def test_xlsx_import_restore_model(self):
        import base64, io
        import openpyxl
        import bi_factory_projects as p
        import bi_factory_analytics_adapter as a
        import bi_data_intake as intake
        import bi_knowledge_domains as domains
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.object(p,"DIR",root/"projects"), patch.object(p,"REGISTRY",root/"projects"/"projects.json"), patch.object(a,"DATABASE",root/"analytics.sqlite3"), patch.object(a,"RAW_DIRECTORY",root/"raw"):
                project=p.create({"name":"Teste fluxo BI","theme":"Vendas"})
                pid=project["id"]
                book=openpyxl.Workbook(); sheet=book.active
                sheet.append(["id_venda","categoria","valor"])
                for row in [(1,"A",10),(2,"B",20),(3,"A",30)]:sheet.append(row)
                buf=io.BytesIO();book.save(buf)
                result=intake.intake(pid,{"mode":"auto","filename":"vendas.xlsx","base64":base64.b64encode(buf.getvalue()).decode()})
                aid=result["analysis_id"]
                self.assertEqual(domains.load(pid)["sources"][0]["analysis_id"],aid)
                self.assertEqual(domains.snapshot(pid,aid)["analysis_id"],aid)
                self.assertTrue((a.RAW_DIRECTORY/aid/"vendas.xlsx").is_file())
                other=p.create({"name":"Outro projeto","theme":"Teste"})
                with self.assertRaises(ValueError):domains.snapshot(other["id"],aid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
