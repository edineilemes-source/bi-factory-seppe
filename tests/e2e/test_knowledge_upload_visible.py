"""Browser regression: local documents are visible before official search.
Uses a real React component with isolated mocked API responses; no real data.
"""
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen
from urllib.parse import unquote
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
WEB=ROOT/"web/bi_factory"

def test_visible_upload_and_pdf_indexing():
    html=WEB/"knowledge-upload-test.html"
    entry=WEB/"knowledge-upload-test.jsx"
    assert not html.exists() and not entry.exists()
    html.write_text('<!doctype html><div id="root"></div><script type="module" src="/knowledge-upload-test.jsx"></script>')
    entry.write_text('import React from "react"; import {createRoot} from "react-dom/client"; import KnowledgeSourceSearch from "./src/KnowledgeSourceSearch.jsx"; createRoot(document.getElementById("root")).render(<KnowledgeSourceSearch project={{id:"test-knowledge",theme:"RREO",scope:"Brasil"}}/>);')
    server=None
    try:
        server=subprocess.Popen([str(WEB/"node_modules/.bin/vite"),"--host","127.0.0.1","--port","8510","--strictPort"],cwd=WEB,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
        url="http://127.0.0.1:8510/knowledge-upload-test.html"
        for _ in range(80):
            assert server.poll() is None
            try:
                with urlopen(url,timeout=1):break
            except OSError:time.sleep(.25)
        else:raise AssertionError("Vite indisponível")
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                calls=[]
                docs=[]
                def api(route):
                    request=route.request
                    endpoint=request.url.rsplit("/",1)[-1]
                    binary=request.headers.get("content-type")=="application/octet-stream"
                    data=json.loads(unquote(request.headers["x-document-metadata"])) if binary else request.post_data_json if request.method=="POST" else None
                    calls.append((endpoint,data))
                    if endpoint=="start":response={"status":"queued"}
                    elif endpoint=="knowledge":response={"items":[]}
                    elif endpoint=="library":response={"documents":docs}
                    elif endpoint=="delete":
                        assert request.method=="POST" and data["confirmed"] is True
                        did=request.url.split("/")[-2]
                        next(d for d in docs if d["id"]==did)["deleted_at"]="now"
                        response={"ok":True,"document_id":did}
                    elif endpoint=="restore":
                        did=request.url.split("/")[-2]
                        next(d for d in docs if d["id"]==did).pop("deleted_at",None)
                        response={"ok":True,"document_id":did}
                    elif endpoint=="view":return route.fulfill(status=200,content_type="text/plain",body="synthetic preview")
                    elif endpoint=="documents":
                        assert data["project_id"]=="test-knowledge"
                        if data["filename"]=="rejected.pdf":
                            return route.fulfill(status=400,json={"error":"Arquivo inválido"})
                        assert binary
                        response={"id":data["filename"],"filename":data["filename"]}
                        docs.append({**response,"title":data["filename"],"type":"document","file_available":True,"sha256":"test","size_bytes":len(request.post_data_buffer)})
                    elif endpoint=="read-documents":
                        assert data["project_id"]=="test-knowledge"
                        response={"read":[{"stats":{"pages_with_text":2,"truncated":False}}]}
                    else:raise AssertionError("Unexpected API "+endpoint)
                    route.fulfill(status=200,json=response)
                page.route("**/api/projects/test-knowledge/**",api)
                page.goto(url)
                panel=page.get_by_role("region",name="Entrada de conhecimento")
                expect(panel).to_be_visible()
                expect(panel.get_by_role("button",name="Adicionar documentos ao conhecimento")).to_be_disabled()
                with page.expect_file_chooser() as chooser:
                    panel.get_by_role("button",name="Selecionar arquivos do computador").click()
                chooser.value.set_files([
                    {"name":"RREO.pdf","mimeType":"application/pdf","buffer":b"%PDF-test"}])
                with page.expect_file_chooser() as chooser:
                    panel.get_by_role("button",name="Selecionar arquivos do computador").click()
                chooser.value.set_files([
                    {"name":"RGF.pdf","mimeType":"application/pdf","buffer":b"%PDF-test2"},
                    {"name":"rejected.pdf","mimeType":"application/pdf","buffer":b"bad"}])
                expect(panel.get_by_role("heading",name="Arquivos selecionados (3)")).to_be_visible()
                panel.get_by_role("button",name="Adicionar documentos ao conhecimento").click()
                expect(panel.get_by_text("RREO.pdf — Texto indexado: 2 página(s)/segmento(s).",exact=False)).to_be_visible()
                expect(panel.get_by_text("RGF.pdf — Texto indexado: 2 página(s)/segmento(s).",exact=False)).to_be_visible()
                expect(panel.get_by_text("rejected.pdf — Não enviado: Arquivo inválido",exact=False)).to_be_visible()
                assert [x[0] for x in calls].count("documents")==3
                assert [x[1]["document_ids"] for x in calls if x[0]=="read-documents"]==[["RREO.pdf"],["RGF.pdf"]]
                assert not any(x[0]=="discover" for x in calls)
                expect(page.get_by_role("button",name="Pesquisar documentos",exact=True)).to_have_count(0)
                expect(page.get_by_label("Após o envio")).to_have_value("index")
                expect(page.get_by_text("2 de 3 arquivo(s) recebido(s).",exact=True)).to_be_visible()
                assert not any(x[0]=="start" for x in calls)
                # Retrying does not re-upload successful files.
                panel.get_by_role("button",name="Adicionar documentos ao conhecimento").click()
                expect(panel.get_by_text("rejected.pdf — Não enviado: Arquivo inválido",exact=False)).to_be_visible()
                assert [x[1]["filename"] for x in calls if x[0]=="documents"]==["RREO.pdf","RGF.pdf","rejected.pdf","rejected.pdf"]
                expect(panel.get_by_role("heading",name="Documentos do projeto (2)")).to_be_visible()
                rows=panel.locator(".knowledgeLibraryRows article")
                expect(rows).to_have_count(2)
                rows.filter(has_text="RREO.pdf").get_by_role("button",name="Visualizar").click()
                preview=panel.get_by_role("region",name="Visualização do documento")
                expect(preview).to_be_visible()
                preview.get_by_role("button",name="Excluir documento").click()
                dialog=panel.get_by_role("dialog",name="Confirmar exclusão")
                expect(dialog).to_be_visible()
                dialog.get_by_role("button",name="Confirmar exclusão").click()
                expect(rows).to_have_count(1)
                expect(rows.filter(has_text="RGF.pdf")).to_be_visible()
                panel.get_by_text("Lixeira (1)",exact=True).click()
                panel.get_by_role("button",name="Restaurar").click()
                expect(rows).to_have_count(2)
                page.reload()
                expect(page.locator(".knowledgeLibraryRows article")).to_have_count(2)
            finally:browser.close()
    finally:
        if server:
            server.terminate()
            try:server.wait(timeout=10)
            except subprocess.TimeoutExpired:server.kill()
        html.unlink(missing_ok=True);entry.unlink(missing_ok=True)


def test_delete_through_real_vite_and_api():
    """Real browser, Vite proxy, HTTP handler and isolated disk; no API stubs."""
    import sys
    import tempfile
    import threading
    from http.server import ThreadingHTTPServer
    from unittest.mock import patch
    sys.path.insert(0,str(ROOT/"scripts"))
    import bi_factory_projects as projects
    from serve_bi_factory_api import Handler
    html=WEB/"knowledge-delete-real-test.html"
    entry=WEB/"knowledge-delete-real-test.jsx"
    assert not html.exists() and not entry.exists()
    server=None
    with tempfile.TemporaryDirectory(prefix="knowledge-delete-") as tmp:
        with patch.object(projects,"DIR",Path(tmp)),patch.object(projects,"REGISTRY",Path(tmp)/"projects.json"):
            project=projects.create({"name":"Acervo teste","theme":"Fiscal"})
            import base64
            from bi_knowledge_library import read_selected
            first=projects.upload({"project_id":project["id"],"filename":"Excluir.txt","base64":base64.b64encode(b"RREO regra de teste").decode()})
            second=projects.upload({"project_id":project["id"],"filename":"Preservar.txt","base64":base64.b64encode(b"RGF regra separada").decode()})
            read_selected({"project_id":project["id"],"document_ids":[first["id"],second["id"]]})
            api=ThreadingHTTPServer(("127.0.0.1",0),Handler)
            worker=threading.Thread(target=api.serve_forever,daemon=True);worker.start()
            try:
                html.write_text('<!doctype html><div id="root"></div><script type="module" src="/knowledge-delete-real-test.jsx"></script>')
                entry.write_text('import React from "react"; import {createRoot} from "react-dom/client"; import KnowledgeSourceSearch from "./src/KnowledgeSourceSearch.jsx"; import "./src/knowledge-workspace.css"; createRoot(document.getElementById("root")).render(<KnowledgeSourceSearch project={'+json.dumps(project)+'}/>);')
                env={**os.environ,"BI_FACTORY_API_PORT":str(api.server_port),"BI_FACTORY_UI_PORT":"8510"}
                server=subprocess.Popen([str(WEB/"node_modules/.bin/vite"),"--host","127.0.0.1","--port","8510","--strictPort"],cwd=WEB,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                url="http://127.0.0.1:8510/knowledge-delete-real-test.html"
                for _ in range(80):
                    assert server.poll() is None
                    try:
                        with urlopen(url,timeout=1):break
                    except OSError:time.sleep(.25)
                else:raise AssertionError("Vite indisponível")
                with sync_playwright() as p:
                    browser=p.chromium.launch(headless=True)
                    try:
                        page=browser.new_page(viewport={"width":1000,"height":500})
                        page.goto(url)
                        rows=page.locator(".knowledgeLibraryRows article")
                        expect(rows).to_have_count(2)
                        rows.filter(has_text="Excluir.txt").get_by_role("button",name="Excluir",exact=True).click()
                        dialog=page.get_by_role("dialog",name="Confirmar exclusão")
                        expect(dialog).to_be_visible()
                        expect(dialog).to_be_in_viewport()
                        dialog.get_by_role("button",name="Cancelar").click()
                        expect(rows).to_have_count(2)
                        rows.filter(has_text="Excluir.txt").get_by_role("button",name="Visualizar").click()
                        page.get_by_role("button",name="Excluir documento",exact=True).click()
                        expect(dialog).to_be_visible()
                        with page.expect_response(lambda r:r.url.endswith("/delete") and r.request.method=="POST") as response:
                            dialog.get_by_role("button",name="Confirmar exclusão").click()
                        assert response.value.ok
                        expect(rows).to_have_count(1)
                        expect(rows.filter(has_text="Preservar.txt")).to_be_visible()
                        page.reload()
                        expect(rows).to_have_count(1)
                        with urlopen("http://127.0.0.1:8510/api/projects/"+project["id"]+"/knowledge-memory") as r:
                            assert json.load(r)["indexed_documents"]==1
                        page.get_by_text("Lixeira (1)",exact=True).click()
                        page.get_by_role("button",name="Restaurar").click()
                        expect(rows).to_have_count(2)
                        page.reload()
                        expect(rows).to_have_count(2)
                        # Simulate a forwarding limit lower than the operator's
                        # 25.92 MiB file, with every valid request passed through
                        # the real Vite proxy to the real Python server.
                        sizes=[]
                        def body_limit(route):
                            request=route.request
                            size=len(request.post_data_buffer or b"")
                            if request.method=="POST":sizes.append(size)
                            if size>2*1024*1024:return route.fulfill(status=413,body="Request too large")
                            route.continue_()
                        page.route("**/api/projects/"+project["id"]+"/**",body_limit)
                        page.get_by_label("Após o envio").select_option("store")
                        payload=b"%PDF-1.4\n"+b"x"*(26*1024*1024)
                        with page.expect_file_chooser() as chooser:
                            page.get_by_role("button",name="Selecionar arquivos do computador").click()
                        chooser.value.set_files({"name":"MDF grande.pdf","mimeType":"application/pdf","buffer":payload})
                        page.get_by_role("button",name="Adicionar documentos ao conhecimento").click()
                        expect(rows).to_have_count(3,timeout=60000)
                        expect(page.get_by_text("MDF grande.pdf — Arquivo recebido.",exact=False)).to_be_visible(timeout=60000)
                        assert len([n for n in sizes if n==1024*1024])==26
                        assert max(sizes)<=1024*1024
                        page.reload()
                        expect(rows).to_have_count(3)
                    finally:browser.close()
            finally:
                if server:
                    server.terminate()
                    try:server.wait(timeout=10)
                    except subprocess.TimeoutExpired:server.kill()
                api.shutdown();api.server_close();worker.join(timeout=5)
                html.unlink(missing_ok=True);entry.unlink(missing_ok=True)
