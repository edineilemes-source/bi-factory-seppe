"""Compilação incremental dos PDFs indexados com o perfil compacto validado.

Usa o banco existente, sem modificar o índice legado nem aprovar candidatos.
Cada trecho concluído é persistido imediatamente. Falhas permanecem pendentes.
"""
import argparse
from collections import Counter
import json
import re
import time
import unittest

from bi_knowledge_compiler import (
    VERSION, digest, compile_chunk, project_sources, open_store, catalog, key
)
from bi_knowledge_compiler_compact import (
    MODEL, ENGINE, extract, request, pick_passage, Failure
)

def chunk_id(doc,page,offset,text):
    return digest(json.dumps([VERSION,doc["id"],doc["sha256"],page,offset,digest(text),MODEL,ENGINE]))

def windows(text):
    """Janelas de até 300 caracteres com sobreposição e início verificável."""
    start=0
    while start<len(text):
        end=min(start+300,len(text))
        if end<len(text):
            split=text.rfind(" ",start+220,end)
            if split>start:
                end=split
        passage=text[start:end]
        if len(passage.strip())>=12:
            yield start,passage
        if end==len(text):
            break
        start=end-40

def document_jobs(doc,entry):
    if entry.get("sha256")!=doc["sha256"]:
        return []
    pages=entry.get("pages",[])
    result=[]
    seen=set()
    def add(page,offset,text):
        cid=chunk_id(doc,page,offset,text)
        if cid not in seen:
            result.append((cid,doc,page,offset,text))
            seen.add(cid)
    try:
        page,offset,text=pick_passage(pages)
        add(page,offset,text)
    except Failure:
        pass
    # Uma janela por página primeiro, depois as demais. Assim não se
    # concentra todo o primeiro lote no início de um documento.
    per_page=[(p["page"],list(windows(p["text"]))) for p in pages]
    for i in range(max((len(w) for _,w in per_page),default=0)):
        for page,ws in per_page:
            if i<len(ws):
                offset,text=ws[i]
                add(page,offset,text)
    return result

def jobs_for(docs,index):
    groups=[document_jobs(d,index.get(d["id"],{})) for d in docs]
    return [group[i] for i in range(max(map(len,groups),default=0))
            for group in groups if i<len(group)]

def prepare(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS compiler_attempts(
          id TEXT PRIMARY KEY, attempts INTEGER NOT NULL,
          category TEXT NOT NULL, last_attempt REAL NOT NULL)""")

def pending(db,jobs):
    complete={r[0] for r in db.execute("SELECT id FROM compiled_chunks")}
    failed={r[0]:r[1] for r in db.execute("SELECT id,attempts FROM compiler_attempts")}
    # Tenta todos os ainda não processados antes de repetir os que falharam.
    return sorted((j for j in jobs if j[0] not in complete),
                  key=lambda j:failed.get(j[0],0))

def summary(db,docs,index,jobs):
    active={d["id"]:d["sha256"] for d in docs}
    ids={j[0] for j in jobs}
    done=ids & {r[0] for r in db.execute("SELECT id FROM compiled_chunks")}
    failed=(ids-done) & {r[0] for r in db.execute("SELECT id FROM compiler_attempts")}
    records=catalog(db,active)
    return {"documentos_ativos":len(docs),"documentos_sem_indice_atual":sum(
        not index.get(d["id"],{}).get("pages") or index[d["id"]].get("sha256")!=d["sha256"] for d in docs),
        "trechos_planejados":len(ids),"trechos_concluidos":len(done),
        "trechos_pendentes":len(ids-done),"trechos_com_falha_pendente":len(failed),
        "candidatos_por_categoria":dict(Counter(r["kind"] for r in records if r["status"]=="candidate")),
        "registros_por_status":dict(Counter(r["status"] for r in records)),
        "observacao":"Cobertura do indice existente, nao prova leitura integral dos PDFs nem qualidade semantica."}

def run(db,jobs,limit,extractor=extract):
    counts=Counter()
    for cid,doc,page,offset,text in pending(db,jobs)[:limit]:
        start=time.monotonic()
        try:
            status=compile_chunk(db,doc,page,offset,text,MODEL,extractor,ENGINE)
            counts[status]+=1
            row={"status":status,"pagina":page}
        except (Failure,ValueError) as exc:
            category=str(exc) if isinstance(exc,Failure) else "VALIDACAO_FALHOU"
            if not re.fullmatch(r"[A-Z0-9_]+",category):
                category="EXTRACAO_FALHOU"
            with db:
                db.execute("""INSERT INTO compiler_attempts VALUES(?,1,?,?)
                  ON CONFLICT(id) DO UPDATE SET attempts=attempts+1,
                  category=excluded.category,last_attempt=excluded.last_attempt""",
                  (cid,category,time.time()))
            counts["failed"]+=1
            row={"status":"failed","pagina":page,"categoria":category}
        row["segundos"]=round(time.monotonic()-start,1)
        print(json.dumps(row),flush=True)
        if row.get("categoria","").startswith(("OLLAMA_HTTP_","OLLAMA_TIMEOUT","OLLAMA_INDISPONIVEL")):
            break
    return dict(counts)

def self_test():
    class Tests(unittest.TestCase):
        def setUp(self):
            self.db=open_store(":memory:")
            prepare(self.db)
            self.doc={"id":"doc","sha256":"a"*64,"title":"Teste"}
            self.text="A capacidade de pagamento e o valor empenhado são conceitos do documento. "*10
            self.index={"doc":{"sha256":"a"*64,"pages":[{"page":1,"text":self.text}]}}
            self.jobs=jobs_for([self.doc],self.index)
        def tearDown(self):
            self.db.close()
        def test_windows(self):
            ws=list(windows(self.text))
            self.assertGreater(len(ws),1)
            self.assertTrue(all(len(s)<=300 and self.text[o:o+len(s)]==s for o,s in ws))
            self.assertEqual(ws[-1][0]+len(ws[-1][1]),len(self.text))
        def test_resume_existing_pilot(self):
            p,o,t=pick_passage(self.index["doc"]["pages"])
            compile_chunk(self.db,self.doc,p,o,t,MODEL,lambda _:[],ENGINE)
            self.assertEqual(len(pending(self.db,self.jobs)),len(self.jobs)-1)
            self.assertEqual(summary(self.db,[self.doc],self.index,self.jobs)["trechos_concluidos"],1)
        def test_failed_retry(self):
            def fail(_):raise Failure("JSON_INVALIDO")
            run(self.db,self.jobs,1,fail)
            self.assertEqual(summary(self.db,[self.doc],self.index,self.jobs)["trechos_com_falha_pendente"],1)
            self.assertNotEqual(pending(self.db,self.jobs)[0][0],self.jobs[0][0])
        def test_old_index(self):
            self.assertEqual(jobs_for([self.doc],{"doc":{"sha256":"b"*64}}),[])
        def test_persist_candidates(self):
            def fake(t):return [{"kind":"concept","name":"CAPAG","quote":t[:30]}]
            self.assertEqual(run(self.db,self.jobs,1,fake),{"compiled":1})
            self.assertEqual(len(catalog(self.db,{"doc":"a"*64})),1)
            self.assertEqual(len(pending(self.db,self.jobs)),len(self.jobs)-1)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    return 0 if result.wasSuccessful() else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",default="pmcg-financas-publicas")
    parser.add_argument("--limit",type=int,default=0,help="0 consulta status; 1 a 100 novos trechos")
    parser.add_argument("--show",action="store_true",help="Exibe nomes e páginas no terminal local")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        raise SystemExit(self_test())
    if not 0<=args.limit<=100:parser.error("limite de 0 a 100")
    root,docs,index=project_sources(args.project)
    db=open_store(root/"knowledge_compiler_v1.sqlite3")
    try:
        prepare(db)
        jobs=jobs_for(docs,index)
        print("ANTES "+json.dumps(summary(db,docs,index,jobs),ensure_ascii=False),flush=True)
        if args.limit:
            models=request("/api/tags",timeout=5).get("models",[])
            if MODEL not in {m.get("name") for m in models}:
                raise Failure("MODELO_LOCAL_AUSENTE")
            print("LOTE "+json.dumps(run(db,jobs,args.limit)),flush=True)
        print("DEPOIS "+json.dumps(summary(db,docs,index,jobs),ensure_ascii=False),flush=True)
        if args.show:
            # Conteúdo apenas no terminal local; nunca publicar em Issue.
            for r in catalog(db,{d["id"]:d["sha256"] for d in docs}):
                print(json.dumps({"id":r["id"],"categoria":r["kind"],"nome":r["name"],
                    "status":r["status"],"pagina":r["evidence"]["page"],
                    "fonte":r["evidence"]["title"]},ensure_ascii=False))
    finally:
        db.close()

if __name__=="__main__":
    main()
