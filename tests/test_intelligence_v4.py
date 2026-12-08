"""Infrastructure only: injected model results, no evidence of comprehension."""
import sys,tempfile,unittest
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from bi_intelligence_lab import Memory
from bi_intelligence_v4 import extract,VERSION

class Fake:
    model="test-double"
    def __init__(self,*responses):self.responses=list(responses)
    def __call__(self,*args):return self.responses.pop(0)
def triple(a,p,b,ref=1):return {"subject":a,"predicate":p,"object":b,"ref":ref}
def review(i=1,d="as_written",a="entity",b="entity",m="asserted"):
    return {"id":i,"direction":d,"source_kind":a,"target_kind":b,"modality":m}
def response(*p):return {"propositions":list(p),"isolated":[]}

class TestReview(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.m=Memory(Path(self.tmp.name)/"intelligence_lab.sqlite3","synthetic")
    def tearDown(self):
        self.m.close();self.tmp.cleanup()
    def test_direction_roles_and_audit(self):
        sid=self.m.teach("O pacote é montado pela operadora. O pacote possui massa.")
        raw=response(triple("O pacote","é montado","operadora"),triple("O pacote","possui","massa",2))
        rev=response(review(d="reverse"),review(2,b="measure"))
        g=extract(self.m,Fake(raw,rev),sid)
        self.assertEqual(g["engine"],VERSION)
        self.assertEqual(g["relations"][0]["source"],"operadora")
        self.assertEqual(g["relations"][0]["target"],"pacote")
        self.assertEqual(next(n for n in g["elements"] if n["name"]=="massa")["kind"],"measure")
        self.assertEqual(self.m.graph(g["graph_id"])["interpretation_audit"]["extraction"]["propositions"][0]["subject"],"O pacote")
    def test_reject_missing_or_duplicate_reviews(self):
        sid=self.m.teach("A Oficina recebe a Peça.")
        raw=response(triple("Oficina","recebe","Peça"))
        for rev in (response(),response(review(),review()),response(review(2)),response(review(d="uncertain"))):
            with self.assertRaises(ValueError):extract(self.m,Fake(raw,rev),sid)
    def test_literal_negative_cannot_be_asserted(self):
        sid=self.m.teach("A Oficina não recebe a Peça.")
        raw=response(triple("Oficina","não recebe","Peça"))
        with self.assertRaisesRegex(ValueError,"negação"):extract(self.m,Fake(raw,response(review())),sid)
        g=extract(self.m,Fake(raw,response(review(m="negated"))),sid)
        self.assertEqual(g["relations"],[])
        self.assertEqual(g["nonasserted"][0]["modality"],"negated")
    def test_source_not_rewritten(self):
        sid=self.m.teach("A Oficina recebe a Peça.")
        with self.assertRaises(ValueError):
            extract(self.m,Fake(response(triple("Oficina","envia","Peça"))),sid)
if __name__=="__main__":unittest.main()
