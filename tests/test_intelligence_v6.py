"""Contract tests only; injected model output is not evidence of comprehension."""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from bi_intelligence_lab import Memory
from bi_intelligence_v6 import extract, VERSION

class Fake:
    model = "test-double"
    def __init__(self, *responses): self.responses = list(responses)
    def __call__(self, *args): return self.responses.pop(0)

def rel(a,p,b,ref=1,mode="asserted"):
    return {"subject":a,"predicate":p,"object":b,"ref":ref,"modality":mode}
def raw(*p,isolated=None):
    return {"propositions":list(p),"isolated":isolated or []}
def types(*k):
    return {"types":[{"id":i+1,"kind":v} for i,v in enumerate(k)]}

class TestV6(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.m = Memory(Path(self.tmp.name)/"lab.sqlite3","synthetic")
    def tearDown(self):
        self.m.close()
        self.tmp.cleanup()
    def test_passive_and_consistent_type(self):
        sid=self.m.teach("A caixa é lacrada pela operadora. A caixa possui massa.")
        g=extract(self.m,Fake(raw(rel("operadora","é lacrada","caixa"),rel("caixa","possui","massa",2)),
                            types("entity","entity","measure")),sid)
        self.assertEqual(g["engine"],VERSION)
        self.assertEqual(len(g["elements"]),3)
        self.assertEqual(g["relations"][0]["source"],"operadora")
        self.assertEqual(g["relations"][0]["target"],"caixa")
        self.assertEqual(g["interpretation_audit"]["inventory"][1]["refs"],[1,2])
    def test_same_label_different_owners(self):
        sid=self.m.teach("A peça possui etiqueta. A caixa possui etiqueta.")
        g=extract(self.m,Fake(raw(rel("peça","possui","etiqueta"),rel("caixa","possui","etiqueta",2)),
                            types("entity","attribute","entity")),sid)
        fields=[n for n in g["elements"] if n["name"]=="etiqueta"]
        self.assertEqual(len(fields),2)
        self.assertNotEqual(fields[0]["owner_id"],fields[1]["owner_id"])
    def test_no_affirmation_on_negative_passage(self):
        sid=self.m.teach("A oficina não recebe a peça.")
        with self.assertRaisesRegex(ValueError,"negação"):
            extract(self.m,Fake(raw(rel("oficina","recebe","peça"))),sid)
        g=extract(self.m,Fake(raw(rel("oficina","não recebe","peça",mode="negated")),
                            types("entity","entity")),sid)
        self.assertEqual(g["relations"],[])
        self.assertEqual(g["nonasserted"][0]["modality"],"negated")
    def test_reject_ambiguous_missing_and_duplicate_types(self):
        sid=self.m.teach("A oficina recebe a peça.")
        for ans in (types("entity"),types("ambiguous","entity"),
                    {"types":[{"id":1,"kind":"entity"},{"id":1,"kind":"entity"}]}):
            with self.assertRaises(ValueError):
                extract(self.m,Fake(raw(rel("oficina","recebe","peça")),ans),sid)
    def test_reject_fabricated_relation(self):
        sid=self.m.teach("A oficina recebe a peça.")
        with self.assertRaises(ValueError):
            extract(self.m,Fake(raw(rel("oficina","despacha","peça"))),sid)
    def test_duplicate_isolated_does_not_create_extra_node(self):
        sid=self.m.teach("A oficina recebe a peça.")
        g=extract(self.m,Fake(raw(rel("oficina","recebe","peça"),
                        isolated=[{"name":"peça","ref":1}]),types("entity","entity")),sid)
        self.assertEqual(len(g["elements"]),2)
        self.assertEqual(len(g["interpretation_audit"]["extraction"]["isolated"]),1)
if __name__=="__main__":unittest.main()
