import sqlite3
import unittest
import tempfile
from pathlib import Path
from bi_knowledge_compiler import (
    open_store, compile_chunk, catalog, review, suggest_columns, validated, chunks,
)

DOC={"id":"doc1","sha256":"a"*64,"title":"Documento sintético"}
TEXT="O valor empenhado corresponde ao compromisso orçamentário assumido."
ITEM={"name":"Valor empenhado","kind":"measure","quote":"O valor empenhado corresponde ao compromisso orçamentário",
      "aliases":["VL_EMP"],"aggregation":"unknown"}

class CompilerTests(unittest.TestCase):
    def setUp(self):
        self.db=open_store(":memory:")
        self.active={"doc1":DOC["sha256"]}
    def tearDown(self):
        self.db.close()
    def test_persistence_resume_and_review(self):
        self.assertEqual(compile_chunk(self.db,DOC,1,0,TEXT,"fixture",lambda _: [ITEM]),"compiled")
        self.assertEqual(compile_chunk(self.db,DOC,1,0,TEXT,"fixture",lambda _: self.fail("Repeated inference")),"skipped")
        rows=catalog(self.db,self.active)
        self.assertEqual(rows[0]["evidence"]["page"],1)
        self.assertEqual(rows[0]["status"],"candidate")
        self.assertEqual(suggest_columns(["VL_EMP"],rows)[0]["status"],"unmapped")
        review(self.db,self.active,rows[0]["id"],"approved")
        result=suggest_columns(["VL_EMP"],catalog(self.db,self.active))[0]
        self.assertEqual(result["matches"][0]["kind"],"measure")
        self.assertEqual(result["aggregation"],"unknown")
        self.assertEqual(catalog(self.db,{"doc1":"b"*64}),[])
        self.assertEqual(catalog(self.db,{}),[])
    def test_reject_fake_evidence(self):
        with self.assertRaises(ValueError):
            compile_chunk(self.db,DOC,1,0,TEXT,"fixture",lambda _: [{**ITEM,"quote":"Referência inventada aqui"}])
        self.assertEqual(self.db.execute("select count(*) from compiled_chunks").fetchone()[0],0)
    def test_relationship_requires_endpoints(self):
        with self.assertRaises(ValueError):
            validated([{**ITEM,"kind":"relationship"}],TEXT)
        item={**ITEM,"kind":"relationship","source":"Empenho","predicate":"origina","target":"Liquidação"}
        self.assertEqual(validated([item],TEXT)[0]["target"],"Liquidação")
    def test_empty_extraction_records_completion(self):
        self.assertEqual(compile_chunk(self.db,DOC,1,0,TEXT,"fixture",lambda _: []),"compiled")
        self.assertEqual(catalog(self.db,self.active),[])
    def test_chunks_overlap(self):
        self.assertEqual(list(chunks("abcdefghijkl",6,2)),[(0,"abcdef"),(4,"efghij"),(8,"ijkl")])
    def test_persistent_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"compiler.sqlite"
            db=open_store(path)
            compile_chunk(db,DOC,1,0,TEXT,"fixture",lambda _: [ITEM])
            db.close()
            db=open_store(path)
            self.assertEqual(len(catalog(db,self.active)),1)
            db.close()
    def test_rejected_candidate_not_used(self):
        compile_chunk(self.db,DOC,1,0,TEXT,"fixture",lambda _: [ITEM])
        cid=catalog(self.db,self.active)[0]["id"]
        review(self.db,self.active,cid,"rejected")
        self.assertEqual(suggest_columns(["VL_EMP"],catalog(self.db,self.active))[0]["matches"],[])

if __name__=="__main__":
    unittest.main()
