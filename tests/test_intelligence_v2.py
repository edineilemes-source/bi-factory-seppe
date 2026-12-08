"""Tests of numbered evidence and two-stage contracts, not semantic intelligence."""
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from bi_intelligence_lab import Memory
from bi_intelligence_v2 import ask,extract,passages,evidence

class Fake:
    model="test-double"
    def __init__(self,*responses):self.responses=list(responses);self.prompts=[]
    def __call__(self,prompt,schema,limit):
        self.prompts.append(prompt)
        return self.responses.pop(0)

class TestV2(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/"intelligence_lab.sqlite3"
    def tearDown(self):self.tmp.cleanup()
    def mem(self):return closing(Memory(self.db,"synthetic"))
    def test_passages_preserve_exact_original(self):
        with self.mem() as m:
            sid=m.teach("Um item custa 3.50 reais.\nOutro item existe! Última frase")
            parts=passages([m.source(sid)])
            self.assertEqual([p["quote"] for p in parts],["Um item custa 3.50 reais.","Outro item existe!","Última frase"])
            self.assertEqual(evidence(parts,2)["source_id"],sid)
            self.assertEqual(evidence(parts,2)["quote"],"Outro item existe!")
            for bad in (0,4,True,"2"):
                with self.assertRaises(ValueError):evidence(parts,bad)
    def test_followup_and_attribution(self):
        with self.mem() as m:
            sid=m.teach("O selo Lume é verde. O selo Lume custa 42 unidades.")
            r=ask(m,Fake({"status":"answered","answer":"Segundo o usuário, verde.","refs":[1],"missing":[]}),"s","Qual a cor do selo Lume?")
            self.assertEqual(r["citations"][0]["quote"],"O selo Lume é verde.")
        with self.mem() as m:
            fake=Fake({"status":"answered","answer":"42 unidades.","refs":[2],"missing":[]})
            r=ask(m,fake,"s","E o custo?")
            self.assertIn("Lume",fake.prompts[0])
            self.assertEqual(r["citations"][0]["source_id"],sid)
            self.assertEqual(r["citations"][0]["kind"],"user_teaching")
    def test_invalid_refs_never_persist_assistant(self):
        with self.mem() as m:
            m.teach("O selo Lume é verde.")
            with self.assertRaises(ValueError):
                ask(m,Fake({"status":"answered","answer":"verde","refs":[2],"missing":[]}),"s","Lume")
            self.assertFalse(any(t["role"]=="assistant" for t in m.history("s")))
    def test_two_stage_links_and_attribute_owner(self):
        with self.mem() as m:
            sid=m.teach("O fornecedor envia o pedido. O pedido possui código.")
            first={"elements":[{"name":"fornecedor","kind":"entity","ref":1},{"name":"pedido","kind":"entity","ref":1},{"name":"código","kind":"attribute","ref":2}]}
            second={"relations":[{"source":1,"target":2,"predicate":"envia","ref":1},{"source":2,"target":3,"predicate":"possui","ref":2}]}
            fake=Fake(first,second)
            r=extract(m,fake,sid)
            self.assertEqual(len(fake.prompts),2)
            self.assertEqual(r["relations"][1]["target"],"código")
            self.assertEqual(r["relations"][1]["evidence"]["quote"],"O pedido possui código.")
            self.assertEqual(m.graph(r["graph_id"])["status"],"candidate")
            for change in ({"source":99},{"ref":2},{"predicate":"recebe"}):
                bad={"relations":[{**second["relations"][0],**change}]}
                with self.assertRaises(ValueError):extract(m,Fake(first,bad),sid)
            invented={"elements":[{"name":"cliente","kind":"entity","ref":1}]}
            with self.assertRaises(ValueError):extract(m,Fake(invented),sid)
    def test_no_sources_means_no_model_call(self):
        with self.mem() as m:
            fake=Fake()
            self.assertEqual(ask(m,fake,"s","Tema desconhecido")["status"],"insufficient")
            self.assertFalse(fake.prompts)
if __name__=="__main__":unittest.main()
