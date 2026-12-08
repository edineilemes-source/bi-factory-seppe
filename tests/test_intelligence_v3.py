"""Contract tests only; injected outputs are not evidence of model comprehension."""
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from bi_intelligence_lab import Memory
from bi_intelligence_v3 import extract

class Fake:
    model="test-double"
    def __init__(self,*p,isolated=None):self.raw={"propositions":list(p),"isolated":isolated or []}
    def __call__(self,prompt,schema,limit):return self.raw

def p(subject,predicate,obj,ref,kind="entity",mode="asserted",subject_kind="entity"):
    return {"subject":subject,"subject_kind":subject_kind,"predicate":predicate,"object":obj,
            "object_kind":kind,"modality":mode,"ref":ref}

class V3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"intelligence_lab.sqlite3"
    def tearDown(self):self.tmp.cleanup()
    def mem(self):return closing(Memory(self.path,"test"))
    def test_repeated_mentions_and_edges_preserve_evidence(self):
        with self.mem() as m:
            sid=m.teach("O Robô envia o Pacote. O Robô envia o Pacote. O Pacote possui massa.")
            g=extract(m,Fake(p("Robô","envia","Pacote",1),p("Robô","envia","Pacote",2),
                            p("Pacote","possui","massa",3,"measure")),sid)
            self.assertEqual(len(g["elements"]),3)
            self.assertEqual(len(g["relations"]),2)
            self.assertEqual(g["relations"][0]["evidences"][0]["quote"],"O Robô envia o Pacote.")
            self.assertEqual(g["mentions_observed"],6)
            self.assertEqual(m.graph(g["graph_id"])["status"],"candidate")
    def test_attributes_with_different_owners(self):
        with self.mem() as m:
            sid=m.teach("O Robô possui código. O Pacote possui código.")
            g=extract(m,Fake(p("Robô","possui","código",1,"attribute"),
                            p("Pacote","possui","código",2,"attribute")),sid)
            attrs=[n for n in g["elements"] if n["kind"]=="attribute"]
            self.assertEqual(len(attrs),2)
            self.assertNotEqual(attrs[0]["owner_id"],attrs[1]["owner_id"])
            self.assertNotEqual(g["relations"][0]["target_id"],g["relations"][1]["target_id"])
    def test_negation_not_promoted_and_stale(self):
        with self.mem() as m:
            doc={"id":"d","title":"Fonte","sha256":"v1","pages":[{"page":1,"text":"O Robô não envia o Pacote."}]}
            m.import_index([doc]);sid=m.search("Robô")[0]["id"]
            g=extract(m,Fake(p("Robô","envia","Pacote",1,mode="negated")),sid)
            self.assertEqual(g["relations"],[])
            self.assertEqual(g["nonasserted"][0]["modality"],"negated")
            m.import_index([{**doc,"sha256":"v2","pages":[{"page":1,"text":"O Robô recolhe o Pacote."}]}])
            self.assertEqual(m.graph(g["graph_id"])["status"],"stale")
    def test_conflicting_type_rejected(self):
        with self.mem() as m:
            sid=m.teach("O Robô envia o Pacote. O Pacote contém a Peça.")
            with self.assertRaisesRegex(ValueError,"Classificações conflitantes"):
                extract(m,Fake(p("Robô","envia","Pacote",1),
                            p("Pacote","contém","Peça",2,subject_kind="event")),sid)
    def test_invalid_evidence_rejected(self):
        with self.mem() as m:
            sid=m.teach("O Robô envia o Pacote.")
            for proposition in (p("Robô","recebe","Pacote",1),p("Robô","envia","Peça",1),p("Robô","envia","Pacote",2)):
                with self.assertRaises(ValueError):extract(m,Fake(proposition),sid)
    def test_isolated_duplicate_does_not_create_node(self):
        with self.mem() as m:
            sid=m.teach("O Robô envia o Pacote.")
            g=extract(m,Fake(p("Robô","envia","Pacote",1),isolated=[{"name":"Robô","kind":"entity","ref":1}]),sid)
            self.assertEqual(len(g["elements"]),2)
if __name__=="__main__":unittest.main()
