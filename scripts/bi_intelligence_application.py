"""Application adapter for the tested offline engines. Explicit candidate only."""
from contextlib import closing
import json
import re
import threading
import time
from uuid import uuid4
from urllib.request import Request
from bi_intelligence_lab import Memory, LocalModel, terms, normalize
from bi_intelligence_v2 import ask, model_for, passages, SYSTEM
from bi_intelligence_v6 import extract as extract_v6
from bi_intelligence_v7 import extract as extract_v7

MODEL="qwen3:4b"
LOCK=threading.RLock()
JOBS={}
MAX_JOBS=30

class ApplicationModel(LocalModel):
    """Compact dialogue profile; structured streaming gives stage-specific errors."""
    def __init__(self,action):
        super().__init__(MODEL,timeout=150,system=SYSTEM)
        self.action=action
        self.metrics=[]
    def __call__(self,prompt,schema,limit):
        try:
            self.identity()
        except TimeoutError as exc:
            raise TimeoutError("Ollama: tempo limite ao consultar identidade do modelo.") from exc
        dialogue=self.action=="ask"
        options={"temperature":0,"num_ctx":4096 if dialogue else 8192,
                 "num_predict":min(limit,224) if dialogue else limit}
        if dialogue:
            prompt="Responda em até 80 palavras, em português. Seja conciso, mantendo as referências.\n"+prompt
        body={"model":self.model,"system":self.system,"prompt":prompt,"format":schema,
              "stream":True,"think":False,"keep_alive":"3m","options":options}
        req=Request("http://127.0.0.1:11434/api/generate",
                    data=json.dumps(body,ensure_ascii=False).encode(),
                    headers={"Content-Type":"application/json"})
        start=time.monotonic()
        chunks=[];size=0;final=None;thinking=0;first=None
        try:
            with self.opener.open(req,timeout=self.timeout) as response:
                while True:
                    line=response.readline(2_000_001)
                    if not line:break
                    size+=len(line)
                    if size>2_000_000:raise ValueError("Resposta Ollama excessiva.")
                    if time.monotonic()-start>210:raise TimeoutError("Limite total de inferência atingido.")
                    if not line.strip():continue
                    item=json.loads(line)
                    if not isinstance(item,dict) or item.get("error"):raise ValueError("Falha retornada pelo Ollama.")
                    piece=item.get("response","")
                    if not isinstance(piece,str):raise ValueError("Fragmento de resposta inválido.")
                    if piece:
                        if first is None:first=round(time.monotonic()-start,2)
                        chunks.append(piece)
                    thinking+=len(item.get("thinking") or "")
                    if item.get("done") is True:
                        final=item;break
        except TimeoutError as exc:
            stage="carregamento/primeiro token" if first is None else "geração"
            raise TimeoutError("Ollama: tempo limite em "+stage+" ("+str(round(time.monotonic()-start,1))+" s).") from exc
        if final is None or final.get("done_reason")=="length":
            raise ValueError("Geração incompleta; limite de saída atingido ou stream interrompido.")
        output=json.loads("".join(chunks))
        if not isinstance(output,dict):raise ValueError("Saída inválida.")
        self.metrics.append({"context":options["num_ctx"],"output_limit":options["num_predict"],
             "first_token_seconds":first,"wall_seconds":round(time.monotonic()-start,2),
             "thinking_characters":thinking,
             **{k:final[k] for k in ("load_duration","prompt_eval_count","prompt_eval_duration","eval_count","eval_duration","total_duration") if isinstance(final.get(k),(int,float))}})
        return output


class ApplicationMemory(Memory):
    """Bound the real-document question context by relevance and passage count."""
    def context(self,question,session):
        sources,history=super().context(question,session)
        words=set(terms(question))
        previous=next((t["body"] for t in reversed(history) if t["role"]=="user"),"")
        history_words=set(terms(previous))
        ranked=[]
        for i,s in enumerate(sources):
            # The pilot splitter has a 100-passage limit across all sources.
            # Split input into short literal windows before calling it, even
            # on pages with hundreds of line breaks.
            text=s["text"]
            for match in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|(?=\n|$))",text):
                quote=match.group().strip()
                for offset in range(0,len(quote),900):
                    part=quote[offset:offset+900].strip()
                    if not part:continue
                    tokens=set(normalize(part).split())
                    direct=len(words & tokens)
                    follow=len(history_words & tokens)
                    ranked.append((direct,follow,i,match.start()+offset,part,s))
        ranked.sort(key=lambda x:(-x[0],-x[1],x[2],x[3]))
        chosen=[];size=0;seen=set()
        for direct,follow,i,offset,part,s in ranked:
            key=(s["id"],part)
            if key in seen or size+len(part)>2000:continue
            if not direct and not follow and chosen and len(chosen)>=4:continue
            # Keep the original source ID, revision and locator; quote remains
            # a literal substring. One candidate may yield a few pilot refs.
            candidate={**s,"text":part}
            if len(passages(chosen+[candidate]))>12:continue
            chosen.append(candidate);size+=len(part);seen.add(key)
            if len(chosen)>=10:break
        return chosen,[{**t,"body":t["body"][:300]} for t in history[-2:]]


def open_memory(pid):
    import bi_factory_projects as projects
    import bi_knowledge_library as library
    projects.get(pid)
    root=projects.DIR/pid
    root.mkdir(parents=True,exist_ok=True)
    path=root/"intelligence_application.sqlite3"
    if path.is_symlink():raise ValueError("Banco de inteligência inválido.")
    m=ApplicationMemory(path,pid)
    try:
        docs=library.list_library(pid)["documents"]
        index=projects._read(library._index_path(pid),{"version":library.INDEX_VERSION,"documents":{}})
        if index.get("version")!=library.INDEX_VERSION:raise ValueError("Índice incompatível.")
        valid=[]
        for d in docs:
            entry=index["documents"].get(d["id"],{})
            if d.get("type")=="document" and d.get("file_available") and not d.get("deleted_at") and d.get("sha256") and entry.get("sha256")==d["sha256"]:
                valid.append({**d,"pages":entry.get("pages",[])})
        m.import_index(valid)
        return m
    except BaseException:
        m.close();raise

def process(pid,data,model=None):
    start=time.monotonic()
    action=data["action"]
    model=model or ApplicationModel(action)
    with closing(open_memory(pid)) as m:
        if action=="teach":
            sid=m.teach(data["text"])
            return {"status":"saved","source_id":sid,"kind":"user_teaching","note":"Ensinamento do usuário, não norma aprovada."}
        if action=="graph":
            sid=data["source_id"]
            extract=extract_v6 if data.get("engine","v6")=="v6" else extract_v7
            result=extract(m,model,sid)
        elif action=="ask":
            result=ask(m,model,data["session"],data["question"])
        elif action=="sources":
            return {"sources":[{k:s[k] for k in ("id","title","locator","kind","revision","text")} for s in m.search(data["question"],limit=8)]}
        elif action=="history":
            return {"turns":m.history(data["session"],limit=30)}
        else:raise ValueError("Ação inválida.")
    return {**result,"model":MODEL,"elapsed_seconds":round(time.monotonic()-start,2),"review_required":True,"inference_metrics":getattr(model,"metrics",[])}

def validate(data,pid):
    if not isinstance(data,dict) or data.get("project_id")!=pid:raise ValueError("Projeto inconsistente.")
    a=data.get("action")
    if a not in ("ask","graph","teach","sources","history"):raise ValueError("Ação inválida.")
    field,limit={"ask":("question",1800),"sources":("question",1800),"graph":("source_id",64),"teach":("text",2000),"history":("session",120)}[a]
    v=data.get(field)
    if not isinstance(v,str) or not v.strip() or len(v)>limit:raise ValueError("Campo inválido.")
    if a in ("ask","history") and not re.fullmatch(r"[A-Za-z0-9_-]{1,120}",str(data.get("session",""))):raise ValueError("Sessão inválida.")
    if a=="graph" and (not re.fullmatch(r"[0-9a-f]{64}",v) or data.get("engine","v6") not in ("v6","v7")):raise ValueError("Fonte ou motor inválido.")
    return dict(data)

def submit(pid,data):
    import bi_factory_projects as projects
    projects.get(pid)
    data=validate(data,pid)
    if data["action"] in ("sources","history"):return process(pid,data)
    with LOCK:
        if any(j["status"] in ("queued","processing") for j in JOBS.values()):
            raise ValueError("Uma consulta de inteligência está em execução. Aguarde a conclusão.")
        while len(JOBS)>=MAX_JOBS:del JOBS[next(iter(JOBS))]
        jid=uuid4().hex
        JOBS[jid]={"project_id":pid,"status":"queued"}
    def worker():
        with LOCK:JOBS[jid]["status"]="processing"
        try:
            result=process(pid,data)
            with LOCK:JOBS[jid].update(status="completed",result=result)
        except Exception as e:
            with LOCK:JOBS[jid].update(status="failed",message=type(e).__name__+": "+str(e)[:240])
    threading.Thread(target=worker,daemon=True,name="bi-intelligence-application").start()
    return {"job_id":jid,"status":"queued"}

def dispatch(handler,method):
    parts=handler.path.split("?")[0].strip("/").split("/")
    if len(parts) not in (4,5) or parts[:2]!=["api","projects"] or parts[3]!="intelligence-local":return False
    pid=parts[2]
    try:
        import bi_factory_projects as projects
        projects.get(pid)
        if method=="GET" and len(parts)==4:
            result={"model":model_for(MODEL).identity(),"status":"experimental","engines":["v6","v7"]}
        elif method=="POST" and len(parts)==4:
            size=int(handler.headers.get("Content-Length","0"))
            if not 1<=size<=32000:raise ValueError("Requisição inválida.")
            result=submit(pid,json.loads(handler.rfile.read(size)))
        elif method=="GET" and len(parts)==5:
            with LOCK:
                job=JOBS.get(parts[4])
                if not job or job["project_id"]!=pid:raise ValueError("Consulta inexistente no projeto.")
                result=dict(job)
        else:raise ValueError("Operação inválida.")
        handler._analytics_send(result,200)
    except (ValueError,KeyError,TypeError,OSError) as e:
        handler._analytics_send({"error":str(e)[:240]},400)
    except Exception:
        handler._analytics_send({"error":"Falha na inteligência local."},500)
    return True
