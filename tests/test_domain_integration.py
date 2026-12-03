"""Integration regression: project/domain binding with the actual legacy CSV profiler."""
import base64
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import bi_factory_projects as projects
import bi_factory_analytics_adapter as analytics
import bi_knowledge_domains as domains

class DomainIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        db=root/"storage"/"bi_factory.sqlite3"
        db.parent.mkdir()
        path=root/"projects"
        for obj,name,value in ((projects,"ROOT",root),(projects,"DIR",path),(projects,"REGISTRY",path/"projects.json"),
                               (analytics,"DATABASE",db),(analytics,"RAW_DIRECTORY",root/"uploads")):
            p=patch.object(obj,name,value);p.start();self.addCleanup(p.stop)
        self.pid=projects.LEGACY_ID
        self.capag=domains.save_action(self.pid,{"name":"CAPAG"},"create")["id"]
        self.payroll=domains.save_action(self.pid,{"name":"Folha"},"create")["id"]
        self.csv=base64.b64encode(b"Matricula,Competencia,Valor\n001,202601,1300.50\n002,202601,2000.50\n").decode()
    def test_profile_and_scope(self):
        result=domains.upload(self.pid,{"domain_id":self.payroll,"filename":"folha.csv","base64":self.csv})
        aid=result["analysis_id"]
        self.assertEqual(domains.snapshot(self.pid,aid)["profile"]["summary"]["total_columns"],3)
        self.assertEqual(domains.listing(self.pid)["sources"][0]["domain_id"],self.payroll)
        with self.assertRaises(ValueError):domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":self.capag,"analysis_id":aid})
        draft=domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":self.payroll,"analysis_id":aid})
        self.assertEqual(draft["domain_id"],self.payroll)
        self.assertTrue(draft["tables"])
        self.assertTrue((projects.DIR/self.pid/"domain-model-drafts"/(draft["id"]+".json")).is_file())
        other=projects.create({"name":"Outro projeto","theme":"Teste"})["id"]
        with self.assertRaises(ValueError):domains.snapshot(other,aid)
    def test_existing_analysis_adopt(self):
        result=analytics.upload({"filename":"legado.csv","base64":self.csv,
            "context":{"project_name":projects.get(self.pid)["name"],"business_domain":"Folha"}})
        aid=result["analysis_id"]
        self.assertIn(aid,[x["analysis_id"] for x in domains.legacy_candidates(self.pid)])
        with self.assertRaises(ValueError):domains.save_action(self.pid,{"domain_id":self.payroll,"analysis_id":aid},"adopt")
        domains.save_action(self.pid,{"domain_id":self.payroll,"analysis_id":aid,"confirmed":True},"adopt")
        self.assertNotIn(aid,[x["analysis_id"] for x in domains.legacy_candidates(self.pid)])
        self.assertEqual(domains.snapshot(self.pid,aid)["profile"]["original_name"],"legado.csv")
    def test_no_spurious_knowledge(self):
        draft=domains.model(self.pid,{"origin":"knowledge","domain_id":self.capag,"mode":"dimensional"})
        self.assertEqual(draft["items"],[])

    def test_field_memory_reused_and_scoped(self):
        import bi_domain_field_semantics as fs
        payload={"domain_id":self.payroll,"filename":"folha.csv","base64":self.csv}
        a=domains.upload(self.pid,payload)["analysis_id"]
        inspected=fs.inspect(self.pid,{"analysis_id":a})
        field=next(f for f in inspected["fields"] if f["name"]=="Valor")
        self.assertIn("measure",field["roles"])
        fs.decide(self.pid,{"analysis_id":a,"field_id":field["field_id"],"role":"measure",
                            "meaning":"Valor da rubrica, sujeito à validação do grão.","confirmed":True})
        restored=next(f for f in fs.inspect(self.pid,{"analysis_id":a})["fields"] if f["name"]=="Valor")
        self.assertEqual(restored["decision"]["role"],"measure")
        draft=domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":self.payroll,"analysis_id":a})
        self.assertTrue(any(f["domain_semantics"] for t in draft["tables"] for f in t["fields"] if f["name"]=="Valor"))
        b=domains.upload(self.pid,{**payload,"domain_id":self.capag,"filename":"outra.csv"})["analysis_id"]
        self.assertFalse(any(f["decision"] for f in fs.inspect(self.pid,{"analysis_id":b})["fields"]))

    def test_conceptual_graph_and_requirements(self):
        from unittest.mock import patch
        q="Liquidez relativa e disponibilidade de caixa são mencionadas."
        def record(rid,name,kind):
            return {"id":rid,"name":name,"kind":kind,"quote":q,"engine":"fixture",
                    "status":"candidate","evidence":{"document_id":"d","sha256":"a"*64,"title":"Teste","page":1}}
        rows=[record("i","Liquidez Relativa","indicator"),record("m","Disponibilidade de caixa","measure")]
        with patch.object(domains,"records_for",return_value=rows):
            draft=domains.model(self.pid,{"origin":"knowledge","domain_id":self.capag,"mode":"dimensional"})
            self.assertEqual(len(draft["graph"]["nodes"]),2)
            item=draft["graph"]["indicator_requirements"][0]
            self.assertEqual(item["inputs"][0]["status"],"cooccurrence_candidate")
            self.assertEqual(item["formula_candidates"],[])
            self.assertTrue((projects.DIR/self.pid/"domain-model-drafts"/(draft["id"]+".json")).is_file())
