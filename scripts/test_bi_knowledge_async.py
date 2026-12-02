"""Regressões offline para consultas por jobs; sem Ollama, rede ou dados reais."""
import sys
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from threading import Event
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bi_knowledge_async as jobs

class KnowledgeAsyncTests(unittest.TestCase):
    def setUp(self):
        with jobs._LOCK:
            jobs._JOBS.clear()
        self.project="pmcg-financas-publicas"

    def _done(self,job_id):
        for _ in range(70):
            result=jobs.status(self.project,job_id)
            if result["status"] in ("completed","failed"):
                return result
            time.sleep(.01)
        self.fail("Trabalho não concluiu no teste sintético")

    def test_completed_question_uses_the_original_answer_contract(self):
        with patch.object(jobs.projects,"get",return_value={"id":self.project}),\
             patch.object(jobs.memory,"ask_question",return_value={
                 "answer_type":"ai_local", "answer":"CAPAG",
                 "evidence":[{"page":8,"document_id":"doc1"}]
             }) as ask:
            receipt=jobs.submit({"project_id":self.project,"question":"O que é CAPAG?"})
            self.assertRegex(receipt["job_id"],r"^[0-9a-f]{32}$")
            result=self._done(receipt["job_id"])
            self.assertEqual(result["status"],"completed")
            self.assertEqual(result["result"]["evidence"][0]["page"],8)
            ask.assert_called_once_with({"project_id":self.project,"question":"O que é CAPAG?"})

    def test_isolation_and_expiration_without_disclosing_other_project(self):
        with patch.object(jobs.projects,"get",return_value={}),\
             patch.object(jobs.memory,"ask_question",return_value={"answer":"ok"}):
            receipt=jobs.submit({"project_id":self.project,"question":"CAPAG?"})
            self.assertEqual(jobs.status("outro-projeto",receipt["job_id"])["status"],"expired")
            self.assertEqual(jobs.status(self.project,"0"*32)["status"],"expired")
            with self.assertRaisesRegex(ValueError,"Identificador"):
                jobs.status(self.project,"../../private")
            self._done(receipt["job_id"])
            with jobs._LOCK:
                jobs._JOBS[receipt["job_id"]]["created"]-=601
            self.assertEqual(jobs.status(self.project,receipt["job_id"])["status"],"expired")

    def test_errors_never_expose_internal_details_or_documents(self):
        def fail(_):
            raise RuntimeError("segredo-pri-vado")
        with patch.object(jobs.projects,"get",return_value={}),\
             patch.object(jobs.memory,"ask_question",side_effect=fail):
            receipt=jobs.submit({"project_id":self.project,"question":"Empenho?"})
            with patch.object(jobs.logging,"exception"):
                result=self._done(receipt["job_id"])
            self.assertEqual(result["status"],"failed")
            self.assertNotIn("segredo",result["message"])

    def test_dispatch_request_routes_get_post_and_leaves_other_paths_intact(self):
        class FakeHandler:
            def __init__(self,path,body=b""):
                self.path=path
                self.headers={"Content-Length":str(len(body))}
                self.rfile=io.BytesIO(body)
                self.sent=None
            def _analytics_send(self,payload,status=200):
                self.sent=(status,payload)
        base="/api/projects/"+self.project+"/ask-knowledge-jobs"
        other=FakeHandler("/api/projects/"+self.project+"/knowledge-memory")
        self.assertFalse(jobs.dispatch_request(other,"GET"))
        self.assertIsNone(other.sent)
        body=json.dumps({"project_id":self.project,"question":"O que é CAPAG?"}).encode()
        handler=FakeHandler(base,body)
        receipt={"status":"queued","job_id":"a"*32}
        with patch.object(jobs,"submit",return_value=receipt) as submit:
            self.assertTrue(jobs.dispatch_request(handler,"POST"))
            self.assertEqual(handler.sent,(200,receipt))
            submit.assert_called_once()
        finished={"status":"completed","result":{"answer_type":"ai_local","answer":"CAPAG"}}
        with patch.object(jobs,"status",return_value=finished) as query:
            handler=FakeHandler(base+"/"+"a"*32)
            self.assertTrue(jobs.dispatch_request(handler,"GET"))
            self.assertEqual(handler.sent,(200,finished))
            query.assert_called_once_with(self.project,"a"*32)
        incorrect=FakeHandler(base,json.dumps({"project_id":"outro","question":"CAPAG"}).encode())
        self.assertTrue(jobs.dispatch_request(incorrect,"POST"))
        self.assertEqual(incorrect.sent[0],400)

    def test_question_limits_and_saturation(self):
        with patch.object(jobs.projects,"get",return_value={}):
            for question in (None,{}, "a", "x"*241):
                with self.assertRaises(ValueError):
                    jobs.submit({"project_id":self.project,"question":question})
            event=Event()
            def hold(_):
                event.wait(3)
                return {"answer":"ok"}
            try:
                with patch.object(jobs.memory,"ask_question",side_effect=hold):
                    ids=[jobs.submit({"project_id":self.project,"question":"CAPAG?"}) for _ in range(5)]
                    self.assertEqual(len(ids),5)
                    with self.assertRaisesRegex(ValueError,"processando"):
                        jobs.submit({"project_id":self.project,"question":"Sexta pergunta?"})
            finally:
                event.set()

if __name__=="__main__":
    unittest.main(verbosity=2)
