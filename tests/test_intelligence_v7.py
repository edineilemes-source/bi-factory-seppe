"""Contract tests for grouped relations; no claim about model quality."""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from bi_intelligence_lab import Memory
from bi_intelligence_v7 import extract, expand_groups

def group(a,p,objects,ref=1):
    return {"subject":a,"predicate":p,"objects":objects,"ref":ref,"modality":"asserted"}
def raw(*groups,refs=None):
    return {"propositions":list(groups),"isolated":[],"reviewed_refs":[1] if refs is None else refs}
class Fake:
    model="test-double"
    def __init__(self,*r):self.r=list(r)
    def __call__(self,*args):return self.r.pop(0)
class TestV7(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.m=Memory(Path(self.tmp.name)/"test.sqlite3","synthetic")
    def tearDown(self):
        self.m.close();self.tmp.cleanup()
    def test_group_expansion(self):
        sid=self.m.teach("A máquina possui cor, massa e comprimento.")
        result=extract(self.m,Fake(raw(group("máquina","possui",["cor","massa","comprimento"])),
            {"types":[{"id":1,"kind":"entity"},{"id":2,"kind":"attribute"},{"id":3,"kind":"measure"},{"id":4,"kind":"measure"}]}),sid)
        self.assertEqual(len(result["relations"]),3)
        self.assertEqual({r["target"] for r in result["relations"]},{"cor","massa","comprimento"})
    def test_compound_name_preserved(self):
        value=expand_groups(raw(group("Empresa","mantém",["Pesquisa e Desenvolvimento"])),[{"ref":1}])
        self.assertEqual(value["propositions"][0]["object"],"Pesquisa e Desenvolvimento")
        self.assertEqual(len(value["propositions"]),1)
    def test_missing_or_duplicate_review(self):
        for refs in ([1],[1,1],[1,2,2],[1,True]):
            with self.assertRaises(ValueError):
                expand_groups(raw(group("X","faz",["Y"]),refs=refs),[{"ref":1},{"ref":2}])
    def test_empty_duplicate_and_excess_objects(self):
        for objects in ([],["X","X"],["X"]*13):
            with self.assertRaises(ValueError):
                expand_groups(raw(group("A","faz",objects)),[{"ref":1}])
    def test_no_fabricated_object(self):
        sid=self.m.teach("A máquina possui massa.")
        with self.assertRaises(ValueError):
            extract(self.m,Fake(raw(group("máquina","possui",["massa","cor"]))),sid)
if __name__=="__main__":unittest.main()
