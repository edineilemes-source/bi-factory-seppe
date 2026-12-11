"""Synthetic project/onboarding HTTP tests. Never touches operational Codespaces data."""
import base64
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import quote
import hashlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import serve_bi_factory_api as api
import bi_factory_projects as projects
from http.server import ThreadingHTTPServer


class ProjectsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        for label,path in (("DIR",root/"projects"),("REGISTRY",root/"projects"/"projects.json")):
            p=patch.object(projects,label,path)
            p.start()
            self.addCleanup(p.stop)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),api.Handler)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.origin=f"http://127.0.0.1:{self.server.server_port}"

    def call(self,path,payload=None,method=None):
        req=Request(self.origin+path,
                    data=json.dumps(payload).encode() if payload is not None else None,
                    headers={"Content-Type":"application/json"} if payload is not None else {},
                    method=method or ("POST" if payload is not None else "GET"))
        with urlopen(req,timeout=12) as r:
            return r.status,json.load(r)

    def test_project_creation_is_persisted_and_legacy_kept(self):
        _,first=self.call("/api/projects")
        self.assertEqual(first["projects"][0]["id"],projects.LEGACY_ID)
        status,item=self.call("/api/projects",{"name":"Almoxarifado","theme":"Controle de estoque","scope":"MS"})
        self.assertEqual(status,201)
        self.assertTrue(item["id"].startswith("prj-"))
        _,result=self.call("/api/projects")
        self.assertEqual(len(result["projects"]),2)
        _,legacy=self.call("/api/projects/"+projects.LEGACY_ID)
        self.assertEqual(legacy["name"],projects.LEGACY["name"])

    def test_knowledge_requests_and_upload_are_scoped(self):
        _,a=self.call("/api/projects",{"name":"Condominio A","theme":"Prestação de contas"})
        _,b=self.call("/api/projects",{"name":"Condominio B","theme":"Finanças"})
        path="/api/projects/"+a["id"]
        status,res=self.call(path+"/research",{"project_id":a["id"],"topic":"Prestação de contas",
                    "scope":"Brasil","categories":["legislacao","sites_oficiais"]})
        self.assertEqual(status,201)
        self.assertEqual(res["type"],"research_request")
        self.assertIn("nenhuma pesquisa",res["note"].lower())
        pdf=b"%PDF-1.4\nsynthetic test pdf only"
        _,uploaded=self.call(path+"/documents",{"project_id":a["id"],"filename":"norma.pdf",
                "title":"Norma local","base64":base64.b64encode(pdf).decode(),
                "source":"Tribunal de Contas"})
        self.assertEqual(uploaded["size_bytes"],len(pdf))
        _,knowledge=self.call(path+"/knowledge")
        self.assertEqual(len(knowledge["items"]),2)
        _,other=self.call("/api/projects/"+b["id"]+"/knowledge")
        self.assertEqual(other["items"],[])
        self.assertTrue((projects.DIR/a["id"]/"originals"/(uploaded["sha256"]+".pdf")).is_file())

    def test_invalid_cross_project_or_file_type_is_rejected(self):
        _,project=self.call("/api/projects",{"name":"Folha","theme":"Folha pagamento"})
        url="/api/projects/"+project["id"]+"/documents"
        for body in [
            {"project_id":"wrong-project","filename":"sample.pdf","base64":"YQ=="},
            {"project_id":project["id"],"filename":"../secret.pdf","base64":"YQ=="},
            {"project_id":project["id"],"filename":"untrusted.exe","base64":"YQ=="},
            {"project_id":project["id"],"filename":"fake.pdf","base64":"YQ=="},
        ]:
            with self.subTest(body=body),self.assertRaises(HTTPError) as cm:
                self.call(url,body)
            self.assertEqual(cm.exception.code,400)
        _,result=self.call("/api/projects/"+project["id"]+"/knowledge")
        self.assertEqual(result["items"],[])


    def test_binary_upload_above_old_limit_and_delete_restore(self):
        _,a=self.call("/api/projects",{"name":"Acervo local","theme":"Fiscal"})
        _,b=self.call("/api/projects",{"name":"Outro","theme":"Outro"})
        path="/api/projects/"+a["id"]
        raw=b"%PDF-1.4\n"+b"test "*((13*1024*1024)//5)
        metadata={"project_id":a["id"],"filename":"Relatório grande.pdf","document_kind":"relatorio"}
        req=Request(self.origin+path+"/documents",data=raw,headers={"Content-Type":"application/octet-stream","X-Document-Metadata":quote(json.dumps(metadata))},method="POST")
        with urlopen(req,timeout=20) as res:
            self.assertEqual(res.status,201)
            doc=json.load(res)
        self.assertGreater(doc["size_bytes"],12*1024*1024)
        self.assertEqual(doc["sha256"],hashlib.sha256(raw).hexdigest())
        url=path+"/documents/"+doc["id"]
        with urlopen(self.origin+url+"/download",timeout=20) as res:
            self.assertEqual(res.read(),raw)
        _,other=self.call("/api/projects/"+b["id"]+"/library")
        self.assertFalse(other["documents"])
        self.call(url,method="DELETE")
        _,lib=self.call(path+"/library")
        self.assertTrue(lib["documents"][0]["deleted_at"])
        with self.assertRaises(HTTPError):urlopen(self.origin+url+"/download",timeout=5)
        self.call(url+"/restore",{"project_id":a["id"]})
        _,lib=self.call(path+"/library")
        self.assertTrue(lib["documents"][0]["file_available"])
        with urlopen(self.origin+url+"/download",timeout=20) as res:
            self.assertEqual(hashlib.sha256(res.read()).hexdigest(),doc["sha256"])

    def test_binary_limit_and_project_scope(self):
        _,a=self.call("/api/projects",{"name":"Acervo","theme":"Fiscal"})
        path="/api/projects/"+a["id"]+"/documents"
        meta={"project_id":"wrong-project","filename":"a.txt"}
        req=Request(self.origin+path,data=b"abc",headers={"Content-Type":"application/octet-stream","X-Document-Metadata":quote(json.dumps(meta))},method="POST")
        with self.assertRaises(HTTPError) as cm:urlopen(req,timeout=5)
        self.assertEqual(cm.exception.code,400)
        meta["project_id"]=a["id"]
        # Exercise the HTTP limit without allocating or sending 100 MiB.
        req=Request(self.origin+path,data=b"abc",headers={"Content-Type":"application/octet-stream","X-Document-Metadata":quote(json.dumps(meta)),"Content-Length":str(projects.MAX_SOURCE+1)},method="POST")
        with self.assertRaises(HTTPError) as cm:urlopen(req,timeout=5)
        self.assertEqual(cm.exception.code,413)


    def test_confirmed_delete_real_persistence_and_retry(self):
        _,a=self.call("/api/projects",{"name":"Acervo exclusão","theme":"Fiscal"})
        _,b=self.call("/api/projects",{"name":"Outro acervo","theme":"Fiscal"})
        base="/api/projects/"+a["id"]
        def upload(name,content):
            return self.call(base+"/documents",{"project_id":a["id"],"filename":name,"base64":base64.b64encode(content).decode()})[1]
        first=upload("Excluir.txt",b"RREO Regra de teste")
        second=upload("Preservar.txt",b"RGF Regra independente")
        self.call(base+"/read-documents",{"project_id":a["id"],"document_ids":[first["id"],second["id"]]})
        endpoint=base+"/documents/"+first["id"]+"/delete"
        for payload in ({"project_id":a["id"]},{"project_id":b["id"],"confirmed":True}):
            with self.assertRaises(HTTPError):self.call(endpoint,payload)
        with self.assertRaises(HTTPError):
            self.call("/api/projects/"+b["id"]+"/documents/"+first["id"]+"/delete",{"project_id":b["id"],"confirmed":True})
        for _ in range(2):
            _,result=self.call(endpoint,{"project_id":a["id"],"confirmed":True})
            self.assertTrue(result["ok"])
            self.assertEqual(result["document_id"],first["id"])
        _,lib=self.call(base+"/library")
        self.assertEqual(lib["total"],1)
        self.assertEqual([d["id"] for d in lib["documents"] if not d.get("deleted_at")],[second["id"]])
        _,memory=self.call(base+"/knowledge-memory")
        self.assertEqual(memory["indexed_documents"],1)
        _,domains=self.call(base+"/domains/list")
        self.assertEqual([d["id"] for d in domains["documents"]],[second["id"]])
        self.assertFalse((projects.DIR/a["id"]/"originals"/(first["sha256"]+".txt")).exists())
        self.assertTrue((projects.DIR/a["id"]/"trash"/(first["sha256"]+".txt")).is_file())
        self.call(base+"/documents/"+first["id"]+"/restore",{"project_id":a["id"]})
        _,lib=self.call(base+"/library")
        self.assertEqual(lib["total"],2)


    def test_chunked_upload_26_mib_integrity_and_reuse(self):
        _,a=self.call("/api/projects",{"name":"Acervo fracionado","theme":"Fiscal"})
        _,b=self.call("/api/projects",{"name":"Outro projeto","theme":"Fiscal"})
        base="/api/projects/"+a["id"]
        endpoint=base+"/document-upload"
        raw=b"%PDF-1.4\n"+b"x"*(26*1024*1024)
        metadata={"project_id":a["id"],"filename":"MDF grande.pdf","size_bytes":len(raw)}
        def start():
            return self.call(endpoint+"/start",metadata)[1]
        info=start()
        sid=info["session_id"]
        chunk=info["chunk_size"]
        self.assertEqual(chunk,1024*1024)
        def send(offset,block,digest=None,origin=endpoint):
            req=Request(self.origin+origin+"/"+sid+"/chunk",data=block,headers={"Content-Type":"application/octet-stream","X-Upload-Offset":str(offset),"X-Chunk-SHA256":digest or hashlib.sha256(block).hexdigest()},method="POST")
            with urlopen(req,timeout=20) as r:return json.load(r)
        with self.assertRaises(HTTPError):self.call(endpoint+"/"+sid+"/finish",{"project_id":a["id"]})
        with self.assertRaises(HTTPError):send(0,raw[:chunk],"0"*64)
        with self.assertRaises(HTTPError):send(chunk,raw[chunk:2*chunk])
        with self.assertRaises(HTTPError):send(0,raw[:chunk],origin="/api/projects/"+b["id"]+"/document-upload")
        for offset in range(0,len(raw),chunk):
            block=raw[offset:offset+chunk]
            self.assertEqual(send(offset,block)["received"],offset+len(block))
            if offset==0:self.assertEqual(send(offset,block)["received"],chunk)
        _,doc=self.call(endpoint+"/"+sid+"/finish",{"project_id":a["id"]})
        self.assertEqual(doc["sha256"],hashlib.sha256(raw).hexdigest())
        self.assertEqual(doc["size_bytes"],len(raw))
        with urlopen(self.origin+base+"/documents/"+doc["id"]+"/download",timeout=20) as r:self.assertEqual(r.read(),raw)
        self.assertFalse((projects.DIR/a["id"]/"upload-staging"/sid).exists())
        # A small identical binary document reuses its exact ID; if deleted,
        # a deliberate re-upload restores it instead of rejecting the user.
        meta={"project_id":a["id"],"filename":"RREO.txt"}
        def binary():
            req=Request(self.origin+base+"/documents",data=b"RREO texto",headers={"Content-Type":"application/octet-stream","X-Document-Metadata":quote(json.dumps(meta))},method="POST")
            with urlopen(req,timeout=20) as r:return json.load(r)
        first=binary()
        duplicate=binary()
        self.assertEqual(duplicate["id"],first["id"])
        self.assertEqual(duplicate["upload_status"],"already_present")
        self.call(base+"/documents/"+first["id"]+"/delete",{"project_id":a["id"],"confirmed":True})
        restored=binary()
        self.assertEqual(restored["id"],first["id"])
        self.assertEqual(restored["upload_status"],"restored")
        _,lib=self.call(base+"/library")
        self.assertEqual(lib["total"],2)


if __name__=="__main__":
    unittest.main()
