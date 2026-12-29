"""Registro de domínios e fontes por projeto; sem cópia de documentos ou dados."""
import json
import re
import sqlite3
from uuid import uuid4
import unittest
from bi_knowledge_compiler import key,project_sources,catalog,open_store

def context(pid):
    import bi_factory_projects as p
    project=p.get(pid)
    root=p.DIR/pid
    return p,project,root/"domain_registry_v1.json"

def load(pid):
    p,_,path=context(pid)
    data=p._read(path,{"version":1,"domains":[],"sources":[]})
    if data.get("version")!=1:raise ValueError("Versão de domínios incompatível.")
    return data

def domain(reg,did):
    d=next((x for x in reg["domains"] if x["id"]==did),None)
    if d is None:raise ValueError("Selecione um domínio do projeto.")
    return d

def create(reg,name):
    if not isinstance(name,str) or not 1<=len(name.strip())<=100 or not key(name):raise ValueError("Informe o nome do domínio.")
    if any(key(d["name"])==key(name) for d in reg["domains"]):raise ValueError("Domínio já cadastrado.")
    d={"id":uuid4().hex,"name":name.strip(),"documents":[]}
    reg["domains"].append(d)
    return d

def assign(reg,did,ids,active):
    d=domain(reg,did)
    if not isinstance(ids,list) or any(not isinstance(i,str) or i not in active for i in ids):
        raise ValueError("Documento indisponível neste projeto.")
    d["documents"]=list(dict.fromkeys(ids))
    return d

def scoped_records(reg,did,records):
    allowed=set(domain(reg,did)["documents"])
    return [r for r in records if r["evidence"]["document_id"] in allowed and r["status"]!="rejected"]

def legacy_candidates(pid):
    # Análises antigas só têm o nome textual do projeto. Não inferir vínculo
    # forte; mostrar metadados mínimos e exigir adoção explícita.
    p,project,_=context(pid)
    database=p.ROOT/"storage"/"bi_factory.sqlite3"
    if not database.is_file():return []
    linked=set()
    for other in p.projects():
        linked.update(s["analysis_id"] for s in load(other["id"])["sources"])
    from bi_exclusao import planilhas_na_lixeira
    linked|=planilhas_na_lixeira()
    db=sqlite3.connect(database.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        rows=db.execute("""SELECT analysis_id, json_extract(profile_json,'$.original_name'),
             json_extract(profile_json,'$.context.business_domain')
             FROM analyses WHERE json_extract(profile_json,'$.context.project_name')=?
             ORDER BY created_at DESC LIMIT 200""",(project["name"],)).fetchall()
        return [{"analysis_id":aid,"name":name,"previous_domain":old} for aid,name,old in rows if aid not in linked]
    except sqlite3.OperationalError:
        return []
    finally:db.close()

def save_action(pid,data,action):
    p,_,path=context(pid)
    with p.LOCK:
        reg=load(pid)
        if action=="create":result=create(reg,data.get("name"))
        elif action=="documents":
            _,docs,_=project_sources(pid)
            result=assign(reg,data.get("domain_id"),data.get("documents"),{d["id"] for d in docs})
        elif action=="adopt":
            if data.get("confirmed") is not True:raise ValueError("Confirme a origem da análise antiga.")
            d=domain(reg,data.get("domain_id"))
            candidate=next((s for s in legacy_candidates(pid) if s["analysis_id"]==data.get("analysis_id")),None)
            if candidate is None:raise ValueError("Análise antiga não disponível para vinculação.")
            result={"analysis_id":candidate["analysis_id"],"name":candidate["name"],"domain_id":d["id"]}
            reg["sources"].append(result)
        elif action=="bind":
            source=source_for(reg,data.get("analysis_id"))
            source["domain_id"]=domain(reg,data.get("domain_id"))["id"]
            result=source
        else:raise ValueError("Operação inválida.")
        p._write(path,reg)
        return result

def listing(pid):
    reg=load(pid)
    _,docs,_=project_sources(pid)
    return {"domains":reg["domains"],"sources":reg["sources"],
            "documents":[{"id":d["id"],"title":d["title"]} for d in docs],"legacy_candidates":legacy_candidates(pid)}

def source_for(reg,aid):
    s=next((s for s in reg["sources"] if s["analysis_id"]==aid),None)
    if s is None:raise ValueError("Fonte não vinculada a este projeto.")
    return s

def upload(pid,data):
    import bi_factory_analytics_adapter as analytics
    p,project,path=context(pid)
    did=data.get("domain_id")
    d=domain(load(pid),did)
    result=analytics.upload({"filename":data.get("filename"),"base64":data.get("base64"),
        "context":{"project_name":project["name"],"business_domain":d["name"],"purpose":data.get("purpose","")}})
    with p.LOCK:
        reg=load(pid);domain(reg,did)
        source={"analysis_id":result["analysis_id"],"name":result["profile"]["original_name"],"domain_id":did}
        reg["sources"].append(source)
        p._write(path,reg)
    return result

def snapshot(pid,aid):
    source=source_for(load(pid),aid)
    import bi_factory_analytics_adapter as analytics
    from bi_structural_model import correct_fields
    result=analytics.get(aid)
    for sheet in result["profile"]["sheets"]:
        sheet["fields"]=correct_fields(source,sheet["fields"])
    return result

def answer(pid,data):
    source_for(load(pid),data.get("analysis_id"))
    import bi_factory_analytics_adapter as analytics
    return analytics.answer(data)

def records_for(pid,did):
    reg=load(pid);domain(reg,did)
    root,docs,_=project_sources(pid)
    db=open_store(root/"knowledge_compiler_v1.sqlite3")
    try:return scoped_records(reg,did,catalog(db,{d["id"]:d["sha256"] for d in docs}))
    finally:db.close()

def conceptual(records,mode):
    from bi_domain_conceptual_model import clean_groups
    if mode not in ("relational","dimensional"):raise ValueError("Tipo de modelo inválido.")
    groups=clean_groups(records)
    # An inventory for conceptual design, not invented relationships or tables.
    allowed={"entity","relationship","concept","rule"} if mode=="relational" else {"entity","relationship","fact","fact_to_review","dimension","measure","indicator","rule"}
    items=[{"name":g["nomes"][0],"kind":g["categoria_sugerida"],"evidence":g["evidencias"][:3],
            "relationship":g.get("relacao")} for g in groups if g["categoria_sugerida"] in allowed]
    return {"mode":mode,"status":"conceptual_inventory","items":items,
            "warnings":["Inventário de candidatos documentais; não constitui esquema lógico validado.",
                        "Dados requeridos, grão, chaves, fórmulas e cardinalidades precisam de confirmação."]}

def model(pid,data):
    from bi_knowledge_integrated import proposal
    did=data.get("domain_id")
    reg=load(pid);domain(reg,did)
    origin=data.get("origin");mode=data.get("mode")
    aid=None
    from bi_domain_conceptual_model import build, compare, indexed_pages
    records=records_for(pid,did)
    if origin=="knowledge":
        result=conceptual(records,mode)
        result["graph"]=build(records,indexed_pages(pid,did))
    elif origin=="data":
        aid=data.get("analysis_id");s=source_for(reg,aid)
        if s["domain_id"]!=did:raise ValueError("Domínio da fonte não corresponde à seleção.")
        if domain(reg,did).get("provisional"):raise ValueError("Confirme o assunto da fonte antes da modelagem.")
        if not s.get("structural_parent") and s["name"].lower().endswith((".xlsx",".xlsm")):
            from bi_structural_intake import preview
            if preview(pid,{"analysis_id":aid})["status"] in ("candidate","blocked"):
                raise ValueError("Revise a estrutura temporal em Entrada de dados e selecione a fonte normalizada.")
        snap=snapshot(pid,aid)
        fields=[{**f,"sheet":sh["name"]} for sh in snap["profile"]["sheets"] for f in sh["fields"]]
        from bi_domain_field_semantics import enrich
        enriched=enrich(pid,aid,fields,records)
        result=proposal(enriched,records,mode,trusted_domain=True)
        from bi_structural_model import proposal as structural_proposal
        result=structural_proposal(s,result,mode)
        result["indicator_requirements"]=compare(build(records,indexed_pages(pid,did)),enriched)
        result["legacy_pipeline"]=snap["pipeline"]
    else:raise ValueError("Origem inválida.")
    p,_,path=context(pid)
    from bi_knowledge_visual import approved_for
    result["reviewed_visual_sources"]=approved_for(pid,set(domain(reg,did)["documents"]))
    result.update({"id":uuid4().hex,"project_id":pid,"domain_id":did,"analysis_id":aid,"origin":origin})
    with p.LOCK:
        p._write(path.parent/"domain-model-drafts"/(result["id"]+".json"),result)
    return result

def _intake_file(handler,pid):
    """POST /api/projects/<pid>/domains/intake-file?filename=&mode=&theme=&subject=&domain_id=
    Corpo = bytes da planilha (application/octet-stream). Sem base64: aceita planilhas grandes
    (até 80 MB). O corpo é sempre lido por inteiro antes de responder, para o navegador e o
    proxy receberem a mensagem de erro em vez de uma conexão cortada."""
    from urllib.parse import parse_qs,urlsplit
    import bi_factory_analytics_adapter as analytics
    import bi_data_intake as intake
    q={k:v[0] for k,v in parse_qs(urlsplit(handler.path).query).items()}
    length=int(handler.headers.get("Content-Length","0") or 0)
    limite=analytics.MAX_RAW_FILE_BYTES
    if length>limite:
        restante=length
        while restante>0:
            bloco=handler.rfile.read(min(restante,1<<20))
            if not bloco:break
            restante-=len(bloco)
        raise ValueError(f"A planilha tem {length/1048576:.0f} MB; o limite é {limite//1048576} MB. Divida por período (ex.: um arquivo por ano) ou salve em CSV.")
    if length<1:raise ValueError("Arquivo vazio.")
    data=handler.rfile.read(length)
    body={"project_id":pid,"filename":q.get("filename"),"mode":q.get("mode") or "new","theme":q.get("theme"),
          "subject":q.get("subject"),"domain_id":q.get("domain_id"),"data":data}
    return intake.intake(pid,body)

def dispatch(handler,method):
    parts=handler.path.split("?")[0].strip("/").split("/")
    if len(parts)!=5 or parts[:2]!=["api","projects"] or parts[3]!="domains":return False
    pid,action=parts[2],parts[4]
    if method=="POST" and action=="intake-file":
        try:
            result=_intake_file(handler,pid)
            payload=json.dumps(result,ensure_ascii=False).encode("utf-8");status=200
        except (ValueError,KeyError,OSError) as e:
            payload=json.dumps({"error":str(e)},ensure_ascii=False).encode("utf-8");status=400
        handler.send_response(status);handler.send_header("Content-Type","application/json; charset=utf-8")
        handler.send_header("Cache-Control","no-store");handler.send_header("Content-Length",str(len(payload)));handler.end_headers()
        handler.wfile.write(payload);return True
    try:
        if method=="GET" and action=="list":result=listing(pid)
        elif method=="POST" and action in ("create","documents","bind","adopt","upload","snapshot","answer","model","fields","interpret-field","decide-field","pipeline-status","prepare","grain","confirm-grain","dimensional","star","intake","classify-source","intake-review","structure-preview","structure-normalize"):
            length=int(handler.headers.get("Content-Length","0"))
            if not 1<=length<=(12*1024*1024 if action in ("upload","intake") else 65536):raise ValueError("Requisição inválida.")
            data=json.loads(handler.rfile.read(length))
            if not isinstance(data,dict) or data.get("project_id")!=pid:raise ValueError("Projeto inconsistente.")
            if action in ("create","documents","bind","adopt"):result=save_action(pid,data,action)
            elif action in ("intake","classify-source","intake-review"):
                import bi_data_intake as intake
                result={"intake":intake.intake,"classify-source":intake.classify,"intake-review":intake.review}[action](pid,data)
            elif action in ("structure-preview","structure-normalize"):
                import bi_structural_intake as structural
                result={"structure-preview":structural.preview,"structure-normalize":structural.normalize}[action](pid,data)
            elif action=="snapshot":result=snapshot(pid,data.get("analysis_id"))
            elif action in ("fields","interpret-field","decide-field"):
                import bi_domain_field_semantics as fs
                result={"fields":fs.inspect,"interpret-field":fs.interpret,"decide-field":fs.decide}[action](pid,data)
            elif action in ("pipeline-status","prepare","grain","confirm-grain","dimensional","star"):
                import bi_domain_pipeline as pipeline
                result=pipeline.execute(pid,data,action)
            else:result={"upload":upload,"answer":answer,"model":model}[action](pid,data)
        else:handler._analytics_send({"error":"Operação de domínio inexistente."},404);return True
        handler._analytics_send(result,200)
    except (ValueError,KeyError,TypeError,OSError) as e:
        handler._analytics_send({"error":str(e)[:200]},400)
    except Exception:handler._analytics_send({"error":"Falha interna no domínio."},500)
    return True

def self_test():
    class Tests(unittest.TestCase):
        def setUp(self):
            self.reg={"domains":[],"sources":[]}
            self.a=create(self.reg,"CAPAG");self.b=create(self.reg,"Folha")
        def test_duplicate(self):
            with self.assertRaises(ValueError):create(self.reg,"capag")
        def test_shared_doc(self):
            for d in (self.a,self.b):assign(self.reg,d["id"],["x"],{"x"})
            self.assertEqual(self.a["documents"],self.b["documents"])
        def test_reject_other_project(self):
            with self.assertRaises(ValueError):assign(self.reg,self.a["id"],["other"],{"x"})
        def test_scope(self):
            assign(self.reg,self.a["id"],["x"],{"x","y"})
            rows=[{"status":"candidate","evidence":{"document_id":d}} for d in ("x","y")]
            self.assertEqual(scoped_records(self.reg,self.a["id"],rows),rows[:1])
            self.assertEqual(scoped_records(self.reg,self.b["id"],rows),[])
        def test_source_scope(self):
            self.reg["sources"]=[{"analysis_id":"a","domain_id":self.a["id"]}]
            self.assertEqual(source_for(self.reg,"a")["domain_id"],self.a["id"])
            with self.assertRaises(ValueError):source_for(self.reg,"b")
        def test_conceptual_empty(self):
            self.assertEqual(conceptual([],"dimensional")["items"],[])
    return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1

if __name__=="__main__":raise SystemExit(self_test())
