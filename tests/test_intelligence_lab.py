"""Infrastructure tests with injected model responses. Not tests of LLM intelligence."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import closing

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from bi_intelligence_lab import Memory,ask,extract,ANSWER,GRAPH

TEACH="No projeto fictício, o selo Brumaflux tem cor violeta e limite de 37 unidades."
DOC="A biblioteca registra empréstimos. Cada empréstimo referencia um exemplar."

class Fake:
    """Only exercise the response contract; never used by the live benchmark."""
    model="test-double"
    def __init__(self,response):
        self.response=response;self.prompts=[]
    def __call__(self,prompt,schema,limit):
        self.prompts.append(prompt)
        return self.response

def cited(quote=TEACH,ref=1):
    return {"status":"answered","answer":"Segundo o usuário, 37 unidades.",
            "citations":[{"ref":ref,"quote":quote}],"missing":[]}

def graph(quote=DOC):
    return {"elements":[
        {"kind":"entity","name":"biblioteca","meaning":"Organização","ref":1,"quote":quote},
        {"kind":"event","name":"empréstimos","meaning":"Eventos registrados","ref":1,"quote":quote}],
        "relations":[{"source":"biblioteca","predicate":"registra","target":"empréstimos","ref":1,"quote":quote}]}

class IntelligenceLabTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"intelligence_lab.sqlite3"
    def tearDown(self):self.tmp.cleanup()
    def mem(self,project="A"):return closing(Memory(self.path,project))
    def test_persistence_and_new_session(self):
        with self.mem() as m:
            sid=m.teach(TEACH)
            self.assertEqual(m.teach(TEACH),sid)
        with self.mem() as m:
            llm=Fake(cited())
            result=ask(m,llm,"new","Qual é o limite do selo Brumaflux?")
            self.assertEqual(result["citations"][0]["source_id"],sid)
            self.assertEqual(result["citations"][0]["kind"],"user_teaching")
            self.assertEqual(len(m.history("new")),2)
        with self.mem() as m:
            llm=Fake(cited())
            ask(m,llm,"new","E o valor?")
            self.assertIn("Brumaflux",llm.prompts[0])
            self.assertEqual(len(m.history("new")),4)
            self.assertEqual(m.history("other"),[])
    def test_project_isolation(self):
        with self.mem("A") as m:
            sid=m.teach(TEACH)
            ask(m,Fake(cited()),"s","Brumaflux")
        with self.mem("B") as m:
            llm=Fake(cited())
            self.assertIsNone(m.source(sid))
            self.assertEqual(m.history("s"),[])
            self.assertEqual(ask(m,llm,"s","Brumaflux")["status"],"insufficient")
            self.assertEqual(llm.prompts,[])
    def test_revision_archives_old_sources_and_graphs(self):
        with self.mem() as m:
            d={"id":"doc","title":"Manual sintético","sha256":"old","pages":[{"page":1,"text":DOC}]}
            self.assertEqual(m.import_index([d]),1)
            sid=m.search("biblioteca")[0]["id"]
            g=extract(m,Fake(graph()),sid)
            self.assertEqual(m.graph(g["graph_id"])["status"],"candidate")
            m.import_index([{**d,"sha256":"new","pages":[{"page":1,"text":"O depósito registra estoque."}]}])
            self.assertIsNone(m.source(sid))
            self.assertEqual(m.search("biblioteca"),[])
            self.assertEqual(m.graph(g["graph_id"])["status"],"stale")
    def test_invalid_citation_rejected(self):
        with self.mem() as m:
            m.teach(TEACH)
            for response in (cited("trecho inventado"),cited(ref=99),{**cited(),"citations":[]}):
                with self.assertRaises(ValueError):ask(m,Fake(response),"s","Brumaflux")
            self.assertFalse(any(t["role"]=="assistant" for t in m.history("s")))
    def test_graph_requires_real_endpoints(self):
        with self.mem() as m:
            sid=m.teach(DOC)
            g=graph();g["relations"][0]["target"]="contrato"
            with self.assertRaises(ValueError):extract(m,Fake(g),sid)
            g=graph();g["elements"][0]["name"]="contrato"
            with self.assertRaises(ValueError):extract(m,Fake(g),sid)
            valid=extract(m,Fake(graph()),sid)
            self.assertEqual(len(valid["relations"]),1)
            self.assertEqual(valid["status"],"candidate")
    def test_assistant_is_not_evidence(self):
        with self.mem() as m:
            m.append("s","assistant","A licença de Jangadex custa 90 reais.")
            self.assertEqual(m.search("Jangadex"),[])
            llm=Fake(cited())
            self.assertEqual(ask(m,llm,"s","Jangadex")["status"],"insufficient")
            self.assertFalse(llm.prompts)
    def test_context_budget(self):
        with self.mem() as m:
            for i in range(6):m.teach(f"Farol teste {i} "+("x"*3000))
            sources,_=m.context("farol","s")
            self.assertLessEqual(sum(len(s["text"]) for s in sources),6500)
            self.assertLessEqual(len(sources),5)
    def test_graph_is_project_scoped(self):
        with self.mem("A") as m:
            gid=extract(m,Fake(graph()),m.teach(DOC))["graph_id"]
        with self.mem("B") as m:self.assertIsNone(m.graph(gid))

if __name__=="__main__":unittest.main()
