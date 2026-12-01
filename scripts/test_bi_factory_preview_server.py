"""Testes offline da prévia sintética, bloqueios de API e arquivos privados."""
import importlib.util
import json
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen, Request

FILE=Path(__file__).with_name("bi_factory_preview_server.py")
spec=importlib.util.spec_from_file_location("bi_factory_preview_server",FILE)
preview=importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)

class PreviewServerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="test-preview-")
        self.dist=Path(self.temp.name)
        (self.dist/"index.html").write_text(
            '<html><body><div id="root"></div></body></html>',encoding="utf-8")
        (self.dist/"assets").mkdir()
        (self.dist/"assets"/"sample.js").write_text("window.PREVIEW=true;")
        self.server=ThreadingHTTPServer(
            ("127.0.0.1",0),partial(preview.PreviewHandler,directory=str(self.dist)))
        self.server.issue_number=123
        self.server.commit_sha="a"*40
        self.worker=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.worker.start()
        self.base="http://127.0.0.1:"+str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(timeout=3)
        self.temp.cleanup()

    def get(self,path):
        with urlopen(self.base+path,timeout=5) as response:
            return response.status,response.headers,response.read().decode("utf-8")

    def test_proof_of_isolation_and_synthetic_data(self):
        status,headers,body=self.get("/__preview_health")
        self.assertEqual(status,200)
        self.assertEqual(json.loads(body)["mode"],"synthetic-readonly")
        self.assertEqual(json.loads(body)["issue"],123)
        self.assertEqual(headers["X-BI-Preview"],"SINTETICO-SOMENTE-LEITURA")
        for path in ("/api/overview","/api/projects","/api/products",
                     "/api/projects/pmcg-financas-publicas/knowledge-memory"):
            status,_,body=self.get(path)
            self.assertEqual(status,200)
            self.assertNotIn("Siconfi",body)
            self.assertIn("PREVIEW",body.upper()) if path=="/api/overview" else None
        _,_,body=self.get("/api/projects/pmcg-financas-publicas/knowledge-memory")
        self.assertEqual(json.loads(body)["indexed_documents"],0)

    def test_frontend_banner_and_only_static_dist(self):
        status,_,body=self.get("/")
        self.assertEqual(status,200)
        self.assertIn("PREVIEW ISOLADO",body)
        self.assertIn("SOMENTE LEITURA",body)
        _,_,asset=self.get("/assets/sample.js")
        self.assertIn("PREVIEW=true",asset)
        for path in ("/.git/config","/storage/working/projects/private","/api/projetos/privados",
                     "/%2e%2e/credentials.json"):
            with self.assertRaises(HTTPError, msg=path):
                self.get(path)

    def test_every_write_method_is_rejected_without_a_backend(self):
        for method in ("POST","PATCH","PUT","DELETE"):
            request=Request(self.base+"/api/projects/pmcg-financas-publicas/index-knowledge",
                            data=b'{"force":true}',method=method)
            with self.assertRaises(HTTPError) as e:
                urlopen(request,timeout=5)
            self.assertEqual(e.exception.code,403,method)
            self.assertIn("nenhuma gravação",e.exception.read().decode("utf-8"))

    def test_candidate_banner_and_no_external_connections(self):
        self.server.server_port=preview.CANDIDATE_PORT
        _,headers,body=self.get("/")
        self.assertIn("CANDIDATO LOCAL",body)
        self.assertIn("SOMENTE LEITURA",body)
        self.assertIn("connect-src 'self'",headers["Content-Security-Policy"])
        _,_,health=self.get("/__preview_health")
        self.assertEqual(json.loads(health)["kind"],"local-overlay-candidate")
        self.assertEqual(json.loads(health)["mode"],"synthetic-readonly")
        self.assertEqual(self.get("/api/overview")[0],200)
    def test_cannot_run_outside_preview_root(self):
        with self.assertRaisesRegex(ValueError,"snapshot isolado"):
            preview.run(self.dist,preview.PORT,123,"a"*40,60)
        self.assertNotIn("urlopen(",FILE.read_text(encoding="utf-8"))
        self.assertNotIn("proxy_pass",FILE.read_text(encoding="utf-8"))

if __name__=="__main__":
    unittest.main(verbosity=2)
