"""Serviço integrado de conhecimento: fila local, catálogo revisável e propostas BI.
Não executa SQL, não aprova grão, não envia documentos a provedores externos.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from collections import Counter
from uuid import uuid4
from bi_knowledge_compiler import project_sources, open_store, catalog, review, key, compile_chunk
import bi_knowledge_compiler_semantic as sem
import bi_knowledge_modeling_focus as focus
import bi_knowledge_fast_scan as fast
from bi_knowledge_compiler_batch import prepare, pending
from bi_knowledge_compiler_compact import MODEL, request, Failure

ROOT=Path(__file__).resolve().parents[1]
LOCK=threading.RLock()
JOBS={}
WORKER=None
CANCEL=threading.Event()
AUTO_QUEUE=set()
AUTO_THREAD=None
LABELS={"concept":"Conceitos","entity":"Entidades","relationship":"Relacionamentos","fact_to_review":"Fatos a revisar","fact":"Fatos","dimension":"Dimensões","measure":"Medidas","indicator":"Indicadores","rule":"Regras","document_reference":"Referências","incomplete_review":"Termos incompletos"}

def state(pid):
    with LOCK:
        return dict(JOBS.get(pid,{"status":"idle","phase":"","processed":0,"failed":0}))

def update(pid,**values):
    with LOCK:JOBS.setdefault(pid,{}).update(values)

def sources(pid):
    root,docs,index=project_sources(pid)
    root.mkdir(parents=True,exist_ok=True)
    return root,docs,index

def db_for(root):
    db=open_store(root/"knowledge_compiler_v1.sqlite3")
    prepare(db)
    return db

def auto_enabled(pid):
    import bi_factory_projects as projects
    projects.get(pid)
    return projects._read(projects.DIR/pid/"compiler_config.json",{}).get("auto") is True

def set_auto(pid,data):
    if type(data.get("auto")) is not bool:raise ValueError("Configuração inválida.")
    import bi_factory_projects as projects
    root,_,_=sources(pid)
    with LOCK:
        projects._write(root/"compiler_config.json",{"auto":data["auto"]})
        if not data["auto"]:AUTO_QUEUE.discard(pid)
    return {"auto":data["auto"]}

def auto_loop():
    global AUTO_THREAD
    while True:
        with LOCK:
            if not AUTO_QUEUE:
                AUTO_THREAD=None
                return
            if WORKER is None or not WORKER.is_alive():
                pid=sorted(AUTO_QUEUE)[0]
                AUTO_QUEUE.remove(pid)
                try:
                    if auto_enabled(pid):start(pid,{"mode":"quick","limit":0},origin="automatic")
                except Exception:
                    update(pid,status="failed",error="AQUISICAO_AUTOMATICA_NAO_INICIADA")
        time.sleep(2)

def notify_documents(pid):
    # Upload never starts the legacy compiler in documentary mode.
    return

def _legacy_notify_documents(pid):
    global AUTO_THREAD
    try:
        if not auto_enabled(pid):return
        with LOCK:
            AUTO_QUEUE.add(pid)
            if AUTO_THREAD is None or not AUTO_THREAD.is_alive():
                AUTO_THREAD=threading.Thread(target=auto_loop,daemon=True,name="bi-compiler-auto")
                AUTO_THREAD.start()
    except Exception:
        update(pid,status="failed",error="FALHA_AGENDAMENTO_AUTOMATICO")

def get_status(pid):
    root,docs,index=sources(pid)
    db=db_for(root)
    try:
        records=catalog(db,{d["id"]:d["sha256"] for d in docs})
        groups=focus.view(records)
        alljobs=sem.planned(docs,index)
        ids={j[0] for j in alljobs}
        done=ids & {r[0] for r in db.execute("SELECT id FROM compiled_chunks")}
        counts=dict(Counter(g["categoria_sugerida"] for g in groups))
        scanned,scan_total=fast.counts(db,fast.jobs(docs,index))
        return {"job":state(pid),"auto":auto_enabled(pid),"documents":len(docs),"indexed":sum(bool(index.get(d["id"],{}).get("pages")) and index[d["id"]].get("sha256")==d["sha256"] for d in docs),
            "planned":len(ids),"done":len(done),"scanned":scanned,"scan_total":scan_total,"records":len(records),"groups":len(groups),"categories":counts,
            "approved":sum(r["status"]=="approved" for r in records),
            "source":"Índice textual existente; cobertura não equivale a validação integral do PDF."}
    finally:db.close()

def get_catalog(pid):
    root,docs,_=sources(pid)
    db=db_for(root)
    try:
        records=catalog(db,{d["id"]:d["sha256"] for d in docs})
        return {"groups":focus.view(records),"rejected":sum(r["status"]=="rejected" for r in records)}
    finally:db.close()

def decision(pid,data):
    root,docs,_=sources(pid)
    db=db_for(root)
    try:
        if data.get("confirmed") is not True:raise ValueError("Confirme a revisão da evidência.")
        review(db,{d["id"]:d["sha256"] for d in docs},data.get("id"),data.get("decision"))
        return {"ok":True}
    finally:db.close()

def run_worker(pid,mode,limit,reprocess=False):
    # A aplicação, não o navegador, executa os lotes. Checkpoints persistem no SQLite.
    lockpath=ROOT/".git/knowledge-compiler-v1/install.lock"
    if not lockpath.parent.is_dir():
        lockpath=ROOT/"storage/working/projects/.compiler.lock"
    db=None
    try:
        with lockpath.open("a") as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise Failure("COMPILADOR_EM_USO")
            update(pid,status="running",phase="indexing")
            # Reaproveita indexação nativa da biblioteca, só se há PDF pendente.
            import bi_knowledge_memory as memory
            for _ in range(20):
                if CANCEL.is_set():break
                before=memory.memory_status(pid)
                if not before.get("pending_documents"):break
                result=memory.index_project({"project_id":pid,"max_files":30})
                if result.get("remaining",0)>=before["pending_documents"]:break
            root,docs,index=sources(pid)
            if CANCEL.is_set():update(pid,status="paused");return
            if not docs:raise Failure("SEM_DOCUMENTOS")
            db=db_for(root)
            update(pid,phase="scan")
            scanned,scan_total=fast.scan(db,fast.jobs(docs,index),CANCEL.is_set,
                lambda n,z:update(pid,scanned=n,scan_total=z),reprocess=reprocess)
            if CANCEL.is_set():
                update(pid,status="paused",phase="");return
            if mode=="quick":
                update(pid,status="completed",phase="",processed=0,failed=0);return
            if MODEL not in {m.get("name") for m in request("/api/tags",timeout=5).get("models",[])}:
                raise Failure("MODELO_LOCAL_AUSENTE")
            # Uma fila semântica por trecho: não repete inferência por categoria.
            jobs=sem.planned(docs,index)
            if mode=="focused":
                jobs=sorted(jobs,key=lambda j:-sum(bool(re.search(p[0],key(j[4]))) for p in focus.PROFILES.values()))
            plans=[("general",sem.ENGINE,jobs,sem.extract)]
            total=0;failed=0
            queues=[]
            for label,engine,jobs,extract in plans:
                attempts={r[0]:r[1] for r in db.execute("SELECT id,attempts FROM compiler_attempts")}
                q=[j for j in pending(db,jobs) if attempts.get(j[0],0)<3]
                queues.append((label,engine,q,extract))
            # Round-robin entre classes, para não esperar todo o acervo antes de obter medidas.
            for i in range(max((len(q) for _,_,q,_ in queues),default=0)):
                for label,engine,q,extract in queues:
                    if i>=len(q):continue
                    if CANCEL.is_set() or (limit and total>=limit):
                        update(pid,status="paused",phase="",processed=total,failed=failed);return
                    _,doc,page,offset,text=q[i]
                    cid=q[i][0]
                    update(pid,phase=label,page=page,processed=total,failed=failed)
                    try:
                        compile_chunk(db,doc,page,offset,text,MODEL,extract,engine)
                    except (Failure,ValueError) as e:
                        reason=str(e) if isinstance(e,Failure) else "VALIDACAO_FALHOU"
                        if not re.fullmatch(r"[A-Z0-9_]+",reason):reason="EXTRACAO_FALHOU"
                        with db:
                            db.execute("""INSERT INTO compiler_attempts VALUES(?,1,?,?)
                            ON CONFLICT(id) DO UPDATE SET attempts=attempts+1,category=excluded.category,last_attempt=excluded.last_attempt""",(cid,reason,time.time()))
                        failed+=1
                        if reason.startswith(("OLLAMA_HTTP_","OLLAMA_TIMEOUT","OLLAMA_INDISPONIVEL")):
                            raise Failure(reason)
                    total+=1
                    update(pid,processed=total,failed=failed)
            update(pid,status="completed_with_pending" if failed else "completed",phase="",processed=total,failed=failed)
    except Failure as e:
        update(pid,status="failed",error=str(e) if re.fullmatch(r"[A-Z0-9_]+",str(e)) else "FALHA_COMPILADOR")
    except Exception as e:
        update(pid,status="failed",error=type(e).__name__)
    finally:
        if db is not None:db.close()

def start(pid,data,*,origin=None):
    raise ValueError("Compilação por IA suspensa nesta versão documental.")

def _legacy_start(pid,data,*,origin=None):
    global WORKER
    sources(pid)
    mode=data.get("mode","quick")
    limit=data.get("limit",20)
    reprocess=data.get("reprocess",False)
    if type(reprocess) is not bool or (reprocess and mode!="quick"):raise ValueError("Reprocessamento integral disponível somente para varredura lexical.")
    origin=origin or ("upload" if data.get("origin")=="upload" else "manual")
    if mode not in ("quick","general","focused","all") or type(limit) is not int or not 0<=limit<=100:
        raise ValueError("Modo ou limite inválido.")
    with LOCK:
        if WORKER is not None and WORKER.is_alive():
            if JOBS.get(pid,{}).get("status") in ("running","queued"):
                if reprocess:raise ValueError("Já existe processamento ativo. Pause ou aguarde antes de refazer.")
                return state(pid)
            raise ValueError("Outro projeto está compilando. Aguarde ou pause a execução.")
        CANCEL.clear()
        JOBS[pid]={"status":"queued","phase":"","processed":0,"failed":0,"mode":mode,"limit":limit,"origin":origin,"reprocess":reprocess,"started_at":time.time()}
        WORKER=threading.Thread(target=run_worker,args=(pid,mode,limit,reprocess),daemon=True,name="bi-knowledge-compiler")
        WORKER.start()
        return state(pid)

def pause(pid):
    with LOCK:
        AUTO_QUEUE.discard(pid)
        if JOBS.get(pid,{}).get("status") in ("running","queued"):
            CANCEL.set()
        return state(pid)

def matches_for(name,records):
    n=key(name)
    if not n:return []
    return [r for r in records if r["status"]!="rejected" and n in {key(r["name"]),*(key(a) for a in r.get("aliases",[]))}]

def proposal(fields,records,mode,*,trusted_domain=False):
    if mode not in ("relational","dimensional"):raise ValueError("Tipo de modelo inválido.")
    if not isinstance(fields,list) or not 1<=len(fields)<=300:raise ValueError("Importe uma fonte com até 300 campos.")
    sheets={}
    for f in fields:
        if not isinstance(f,dict):raise ValueError("Campo inválido.")
        name=f.get("original_name")
        sheet=f.get("sheet")
        if not isinstance(name,str) or not 1<=len(name)<=200 or not isinstance(sheet,str) or not 1<=len(sheet)<=200:raise ValueError("Nome de campo/aba inválido.")
        typ=str(f.get("detected_type","unknown"))[:80]
        observed=f.get("semantic_role_candidate","unknown")
        if observed not in ("identifier","code","measure","date","time_component","category","description","boolean","unknown"):observed="unknown"
        m=matches_for(name,records)
        approved=[r for r in m if r["status"]=="approved"]
        suggested=observed
        approved_kinds={focus.triage(r)[0] for r in approved}
        if approved_kinds=={"measure"}:suggested="measure"
        elif approved_kinds=={"dimension"}:suggested="category"
        if trusted_domain:
            from bi_domain_field_semantics import compatible
            if not compatible(f,suggested):suggested=observed
        decision=f.get("domain_semantics") if trusted_domain else None
        if decision:
            suggested=decision["role"]
        row={"name":name,"type":typ,"role":suggested,"profile_role":observed,
             "domain_semantics":decision,
             "key_candidate":f.get("is_candidate_key") is True,
             "aggregation":"unknown",
             "knowledge":[{"name":r["name"],"kind":r["kind"],"status":r["status"],"evidence":r["evidence"]} for r in ((f.get("domain_matches") or m) if trusted_domain else m)[:8]]}
        sheets.setdefault(sheet,[]).append(row)
    tables=[];relations=[];warnings=[]
    for sheet,cols in sheets.items():
        keys=[f["name"] for f in cols if f["key_candidate"]]
        if mode=="relational":
            tables.append({"name":sheet,"kind":"entity_candidate","fields":cols,"candidate_keys":keys,"grain":"não confirmado"})
        else:
            measures=[f for f in cols if f["role"]=="measure"]
            dimensions=[f for f in cols if f["role"] in ("date","time_component","category","code","boolean")]
            unresolved=[f for f in cols if f not in measures and f not in dimensions]
            tables.append({"name":"Fato candidato · "+sheet,"kind":"fact_candidate","fields":cols,
                           "measures":[f["name"] for f in measures],"dimension_axes":[f["name"] for f in dimensions],
                           "unresolved":[f["name"] for f in unresolved],"grain":"não confirmado","candidate_keys":keys})
            if not measures:warnings.append(sheet+": nenhuma medida identificada; fato não demonstrado.")
            for f in dimensions:
                dim="Dimensão candidata · "+sheet+" / "+f["name"]
                tables.append({"name":dim,"kind":"dimension_candidate","fields":[f],"candidate_keys":[],"grain":"não confirmado"})
                relations.append({"from":"Fato candidato · "+sheet,"to":dim,"field":f["name"],"status":"hipótese de eixo; chave/cardinalidade não verificadas"})
    if mode=="relational":
        for i,(a,cols) in enumerate(sheets.items()):
            for b,other in list(sheets.items())[i+1:]:
                for f in cols:
                    for g in other:
                        if key(f["name"])==key(g["name"]) and f["type"]==g["type"] and (f["key_candidate"] or g["key_candidate"]):
                            relations.append({"from":a,"to":b,"field":f["name"],"status":"nome/tipo e chave amostral; integridade referencial não verificada"})
    warnings.extend(["Perfil amostral: nenhuma chave, cardinalidade ou grão está homologado.",
        "Não somar medidas sem confirmar aditividade e granularidade. Nenhum DDL ou ETL foi executado.",
        "Correspondências documentais são sugestões; decisões de campo validadas no domínio podem ser reutilizadas. Ausência de correspondência não implica ausência de conhecimento."])
    return {"mode":mode,"status":"draft","tables":tables,"relationships":relations,"warnings":warnings}

def generate(pid,data):
    root,docs,_=sources(pid)
    db=db_for(root)
    try:
        records=catalog(db,{d["id"]:d["sha256"] for d in docs})
        result=proposal(data.get("fields"),records,data.get("mode"))
        result["id"]=uuid4().hex
        result["created_at"]=time.time()
        result["project_id"]=pid
        result["analysis_id"]=str(data.get("analysis_id",""))[:100]
        import bi_factory_projects as projects
        projects._write(root/"compiler_model_draft.json",result)
        return result
    finally:db.close()

def saved(pid):
    root,_,_=sources(pid)
    import bi_factory_projects as projects
    result=projects._read(root/"compiler_model_draft.json",None)
    return {"draft":result}

def dispatch(handler,method):
    import bi_knowledge_domains
    if bi_knowledge_domains.dispatch(handler,method):return True
    path=handler.path.split("?")[0].strip("/").split("/")
    if len(path)!=5 or path[:2]!=["api","projects"] or path[3]!="compiler":return False
    pid,action=path[2],path[4]
    try:
        if method=="GET" and action in ("status","catalog","draft"):
            result={"status":get_status,"catalog":get_catalog,"draft":saved}[action](pid)
        elif method=="POST" and action in ("start","pause","review","model","settings"):
            length=int(handler.headers.get("Content-Length","0"))
            if not 1<=length<=2*1024*1024:raise ValueError("Requisição inválida.")
            data=json.loads(handler.rfile.read(length))
            if not isinstance(data,dict) or data.get("project_id")!=pid:raise ValueError("Projeto inconsistente.")
            if action=="pause":result=pause(pid)
            else:result={"start":start,"review":decision,"model":generate,"settings":set_auto}[action](pid,data)
        else:
            handler._analytics_send({"error":"Operação do compilador inexistente"},404);return True
        handler._analytics_send(result,200)
    except (ValueError,KeyError,TypeError,OSError) as e:
        handler._analytics_send({"error":str(e)[:200]},400)
    except Exception:
        handler._analytics_send({"error":"Falha interna do compilador"},500)
    return True

def self_test():
    import unittest
    class Tests(unittest.TestCase):
        def field(self,n,role="unknown",k=False,s="Dados"):
            return {"original_name":n,"sheet":s,"detected_type":"numeric","semantic_role_candidate":role,"is_candidate_key":k}
        def test_star(self):
            p=proposal([self.field("Ano","date"),self.field("Valor","measure")],[],"dimensional")
            self.assertEqual(p["tables"][0]["measures"],["Valor"])
            self.assertEqual(p["tables"][0]["grain"],"não confirmado")
            self.assertEqual(p["tables"][0]["fields"][1]["aggregation"],"unknown")
        def test_relational(self):
            p=proposal([self.field("Código",k=True,s="A"),self.field("Código",s="B")],[],"relational")
            self.assertEqual(len(p["relationships"]),1)
            self.assertIn("não verificada",p["relationships"][0]["status"])
        def test_candidate_not_approved(self):
            r={"name":"Valor","kind":"measure","status":"candidate","evidence":{}}
            p=proposal([self.field("Valor")],[r],"dimensional")
            self.assertEqual(p["tables"][0]["measures"],[])
        def test_approved_match(self):
            r={"name":"Receita total","kind":"measure","status":"approved","evidence":{}}
            p=proposal([self.field("Receita total")],[r],"dimensional")
            self.assertEqual(p["tables"][0]["measures"],["Receita total"])
        def test_empty(self):
            with self.assertRaises(ValueError):proposal([],[],"relational")
    return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1

if __name__=="__main__":
    raise SystemExit(self_test())
