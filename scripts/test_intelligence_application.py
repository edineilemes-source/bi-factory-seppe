"""Application contract using isolated project data and injected model responses."""
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bi_factory_projects as projects
import bi_knowledge_library as library
import bi_intelligence_application as app
from contextlib import closing

class Fake:
    model="qwen3:4b"
    def __init__(self,*answers):self.answers=list(answers)
    def __call__(self,*args):return self.answers.pop(0)

class AppTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=projects.DIR,projects.REGISTRY
        projects.DIR=Path(self.tmp.name)
        projects.REGISTRY=projects.DIR/"projects.json"
        self.pid=projects.LEGACY_ID
        self.root=projects.DIR/self.pid;self.root.mkdir()
        self.doc={"id":"doc1","type":"document","title":"Fonte sintética","sha256":"a"*64,"file_available":True}
        self.patcher=patch.object(library,"list_library",return_value={"documents":[self.doc]})
        self.patcher.start()
        projects._write(library._index_path(self.pid),{"version":library.INDEX_VERSION,"documents":{"doc1":{"sha256":"a"*64,"pages":[{"page":7,"text":"O veículo possui massa. O veículo possui cor."}]}}})
    def tearDown(self):
        self.patcher.stop()
        projects.DIR,projects.REGISTRY=self.old
        self.tmp.cleanup()
    def test_question_and_history(self):
        r=app.process(self.pid,{"action":"ask","session":"principal","question":"Qual veículo possui massa?"},Fake({"status":"answered","answer":"O veículo possui massa.","refs":[1],"missing":[]}))
        self.assertEqual(r["basis"],"local_model_candidate")
        self.assertEqual(r["citations"][0]["revision"],"a"*64)
        self.assertTrue(r["review_required"])
        self.assertEqual(len(app.process(self.pid,{"action":"history","session":"principal"})["turns"]),2)
    def test_extraction_both_engines(self):
        sources=app.process(self.pid,{"action":"sources","question":"veículo massa"})["sources"]
        self.assertTrue(sources)
        sid=sources[0]["id"]
        types={"types":[{"id":1,"kind":"entity"},{"id":2,"kind":"measure"},{"id":3,"kind":"attribute"}]}
        flat={"propositions":[{"subject":"veículo","predicate":"possui","object":"massa","modality":"asserted","ref":1},{"subject":"veículo","predicate":"possui","object":"cor","modality":"asserted","ref":2}],"isolated":[]}
        grouped={"propositions":[{"subject":"veículo","predicate":"possui","objects":["massa"],"modality":"asserted","ref":1},{"subject":"veículo","predicate":"possui","objects":["cor"],"modality":"asserted","ref":2}],"isolated":[],"reviewed_refs":[1,2]}
        for engine,raw in (("v6",flat),("v7",grouped)):
            r=app.process(self.pid,{"action":"graph","source_id":sid,"engine":engine},Fake(raw,types))
            self.assertEqual(r["status"],"candidate")
            self.assertEqual(len(r["relations"]),2)
            with closing(app.open_memory(self.pid)) as m:
                self.assertEqual(m.graph(r["graph_id"])["status"],"candidate")
    def test_teaching_and_source_revocation(self):
        sid=app.process(self.pid,{"action":"teach","text":"O código interno identifica a unidade."})["source_id"]
        self.doc["deleted_at"]="removed"
        with closing(app.open_memory(self.pid)) as m:
            self.assertEqual(m.source(sid)["kind"],"user_teaching")
            self.assertFalse(m.search("veículo"))
    def test_dense_pdf_passages_reach_model_with_literal_evidence(self):
        page="\n".join("Item "+str(i)+"." for i in range(180))
        page+="\nCAPAG considera indicadores de capacidade de pagamento."
        projects._write(library._index_path(self.pid),{"version":library.INDEX_VERSION,"documents":{"doc1":{"sha256":"a"*64,"pages":[{"page":7,"text":page}]}}})
        import bi_intelligence_v2 as v2
        with closing(app.open_memory(self.pid)) as m:
            raw=m.search("CAPAG")
            self.assertTrue(raw)
            with self.assertRaisesRegex(ValueError,"limite de referências"):
                v2.passages(raw)
            selected,_=m.context("O que é CAPAG?", "principal")
            parts=v2.passages(selected)
            self.assertLessEqual(len(parts),32)
            self.assertIn("CAPAG",parts[0]["quote"])
            self.assertTrue(all(p["quote"] in page for p in parts))
        r=app.process(self.pid,{"action":"ask","session":"principal","question":"O que é CAPAG?"},Fake({"status":"answered","answer":"CAPAG considera indicadores.","refs":[1],"missing":[]}))
        self.assertEqual(r["basis"],"local_model_candidate")
        self.assertIn("CAPAG",r["citations"][0]["quote"])
        self.assertEqual(r["citations"][0]["revision"],"a"*64)

    def test_compact_ollama_stream(self):
        import io,json
        model=app.ApplicationModel("ask")
        response=io.BytesIO(b'{"response":"{\\"status\\":","done":false}\n{"response":"\\"answered\\"}","done":false}\n{"done":true,"done_reason":"stop","eval_count":8,"prompt_eval_count":25}\n')
        with patch.object(model,"identity",return_value={"name":app.MODEL}),patch.object(model.opener,"open",return_value=response) as opened:
            result=model("Pergunta",{},320)
        self.assertEqual(result,{"status":"answered"})
        body=json.loads(opened.call_args.args[0].data)
        self.assertTrue(body["stream"])
        self.assertFalse(body["think"])
        self.assertEqual(body["options"]["num_ctx"],4096)
        self.assertEqual(body["options"]["num_predict"],224)
        self.assertEqual(model.metrics[0]["eval_count"],8)
    def test_stream_rejects_truncated_output(self):
        import io
        model=app.ApplicationModel("ask")
        with patch.object(model,"identity",return_value={}),patch.object(model.opener,"open",return_value=io.BytesIO(b'{"response":"{}","done":true,"done_reason":"length"}\n')):
            with self.assertRaisesRegex(ValueError,"Geração incompleta"):model("Pergunta",{},320)
    def test_stream_timeout_identifies_stage(self):
        model=app.ApplicationModel("ask")
        with patch.object(model,"identity",return_value={}),patch.object(model.opener,"open",side_effect=TimeoutError("timed out")):
            with self.assertRaisesRegex(TimeoutError,"primeiro token"):model("Pergunta",{},320)

    def test_validation(self):
        for data in ({"project_id":"other","action":"ask"},{"project_id":self.pid,"action":"graph","source_id":"bad"},{"project_id":self.pid,"action":"ask","question":"x","session":"../"}):
            with self.assertRaises(ValueError):app.validate(data,self.pid)
if __name__=="__main__":unittest.main(verbosity=2)
