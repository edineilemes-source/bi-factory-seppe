#!/usr/bin/env python3
"""Preserva pergunta integral no RAG sem perder a busca focal do PDF.

Instalador restrito ao Codespaces BI Factory. Protege personalizações locais,
PDFs, banco, catálogo, imagens, layouts, editor e dados.
Só toca dois módulos Python, se as âncoras locais exatas forem reconhecidas.
Testa o candidato com Ollama REAL antes de qualquer gravação; backup e rollback.
"""
from __future__ import annotations
import ast
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT=Path("/workspaces/bi-factory-seppe")
MEMORY=ROOT/"scripts/bi_knowledge_memory.py"
LIBRARY=ROOT/"scripts/bi_knowledge_library.py"
STARTER=ROOT/"scripts/start_bi_factory_codespaces.sh"
BACKUPS=ROOT/".git/bi-factory-bridge-v2/backups"
QUESTION="O que é CAPAG e quais são seus principais indicadores?"
PROJECT="pmcg-financas-publicas"
MARKER="# BI_FACTORY_RAG_FULL_QUESTION_V1"
LOCAL_PROFILE_MARKER="# BI_FACTORY_OLLAMA_RAG_CTX_ADAPT_V1"
MAX_MODULE=300000

def sha(data):
    return hashlib.sha256(data).hexdigest()

def module_bytes(path):
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError("ARQUIVO_LOCAL_INSEGURO_"+path.name)
    if path.stat().st_size>MAX_MODULE:
        raise RuntimeError("ARQUIVO_GRANDE_"+path.name)
    return path.read_bytes(),stat.S_IMODE(path.stat().st_mode)

def function_range(source,name):
    tree=ast.parse(source)
    targets=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name==name]
    if len(targets)!=1:raise RuntimeError("FUNCAO_AUSENTE_OU_DUPLICADA_"+name)
    lines=source.splitlines(keepends=True)
    node=targets[0]
    return sum(map(len,lines[:node.lineno-1])),sum(map(len,lines[:node.end_lineno]))

def replace_in_func(source,name,needle,replacement,required_marker=None):
    if MARKER in source:raise RuntimeError("CORRECAO_JA_APLICADA_"+name)
    start,end=function_range(source,name)
    body=source[start:end]
    if required_marker is not None and body.count(required_marker)!=1:
        raise RuntimeError("PERFIL_LOCAL_DESCONHECIDO")
    if body.count(needle)!=1:
        raise RuntimeError("ANCORA_LOCAL_DESCONHECIDA_"+name)
    body=body.replace(needle,replacement,1)
    updated=source[:start]+body+source[end:]
    compile(updated,name,"exec")
    if updated[:start]!=source[:start] or updated[start+len(body):]!=source[end:]:
        raise RuntimeError("ALTERACAO_FORA_DA_FUNCAO_"+name)
    return updated

def patch_memory(source):
    return replace_in_func(
        source,"ask_question",
        '    generated=library.interpret_for_model({"project_id":pid,"question":concept})',
        '    '+MARKER+'\n'
        '    generated=library.interpret_for_model({"project_id":pid,"question":question,"search_query":concept})'
    )

# Testa prompts mais enxutos sem voltar ao contexto que causou HTTP 500.
# Cada perfil mantém as fontes documentais; apenas a quantidade transmitida
# ao modelo é limitada. As evidências completas continuam disponíveis na UI.
PROFILES=(
    ("COMPACTO_2",2,260,1024),
    ("COMPACTO_2_1280",2,260,1280),
    ("MINIMO_1",1,300,1024),
)

def patch_library(source,profile=PROFILES[0]):
    name,count,characters,context=profile
    if MARKER in source:raise RuntimeError("CORRECAO_JA_APLICADA_INTERPRETADOR")
    start,end=function_range(source,"interpret_for_model")
    body=source[start:end]
    if body.count(LOCAL_PROFILE_MARKER)!=1:
        raise RuntimeError("PERFIL_LOCAL_DESCONHECIDO")
    before='    evidence=query_concepts(pid,question,limit=5)'
    if body.count(before)!=1:
        raise RuntimeError("ANCORA_LOCAL_DESCONHECIDA_interpret_for_model")
    body=body.replace(before,
        '    search_query=payload.get("search_query",question)\n'
        '    evidence=query_concepts(pid,search_query,limit=5)',1)
    # O prompt original contém cabeçalhos longos, hashes e várias instruções.
    # A geração compacta mantém a mesma validação das referências já existente.
    before='    body=json.dumps({"model":model,"stream":False,"format":"json","think":False,'
    if body.count(before)!=1:
        raise RuntimeError("ANCORA_PROMPT_LOCAL_DESCONHECIDA")
    if body.count('"num_predict":220,"num_ctx":1024')!=1:
        raise RuntimeError("PERFIL_OLLAMA_LOCAL_MODIFICADO")
    compact=(
        '    '+MARKER+'\n'
        '    system=("Responda em português somente com base nas fontes. '
        'Não invente normas, definições ou fórmulas. '
        'Se faltar informação, indique não demonstrado nas fontes. '
        'Responda em JSON com chaves explicacao, tipo_sugerido, '
        'formula_sugerida, referencias (números como [1]) e lacunas. '
        'Escreva uma explicação objetiva da pergunta em até 80 palavras.")\n'
        '    snippets=[f"[{i}] {str(item.get(chr(116)+chr(105)+chr(116)+chr(108)+chr(101),chr(32)))[:48]} '
        '(p. {item[chr(112)+chr(97)+chr(103)+chr(101)]}): {str(item[chr(101)+chr(120)+chr(99)+chr(101)+chr(114)+chr(112)+chr(116)])[:'
        +str(characters)+']}" '
        'for i,item in enumerate(evidence["matches"][:'+str(count)+'],1)]\n'
    )
    # O código gerado usa apenas dados das mesmas evidências, sem novos acessos.
    body=body.replace(before,compact+before,1)
    if context!=1024:
        body=body.replace('"num_predict":220,"num_ctx":1024',
                          '"num_predict":220,"num_ctx":'+str(context),1)
    updated=source[:start]+body+source[end:]
    compile(updated,str(LIBRARY),"exec")
    if updated[:start]!=source[:start] or updated[start+len(body):]!=source[end:]:
        raise RuntimeError("ALTERACAO_FORA_DA_FUNCAO_INTERPRETADOR")
    return updated

def processes():
    result=[]
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():continue
        try:
            cmd=(p/"cmdline").read_bytes().replace(b"\0",b" ").decode("utf-8","replace")
            if "scripts/serve_bi_factory_api.py" in cmd and (p/"cwd").resolve()==ROOT:
                result.append(int(p.name))
        except (OSError,ValueError):
            continue
    return result

def model_env(pid):
    raw=(Path("/proc")/str(pid)/"environ").read_bytes()
    config={}
    for key in (b"BI_KNOWLEDGE_OLLAMA_MODEL",b"BI_KNOWLEDGE_OLLAMA_URL"):
        found=[entry.split(b"=",1)[1].decode("utf-8","replace") for entry in raw.split(b"\0") if entry.startswith(key+b"=")]
        if len(found)>1:raise RuntimeError("CONFIG_MODELO_DUPLICADA")
        config[key.decode()]=found[0] if found else ""
    if config["BI_KNOWLEDGE_OLLAMA_MODEL"]!="qwen3:1.7b" or config["BI_KNOWLEDGE_OLLAMA_URL"] not in ("","http://localhost:11434","http://127.0.0.1:11434"):
        raise RuntimeError("MODELO_LOCAL_INCOMPATIVEL")
    return config

def http_ok(port,path):
    try:
        with urlopen("http://127.0.0.1:"+str(port)+path,timeout=6) as r:return r.status==200
    except OSError:return False

def _status_code(status):
    """Somente categorias de falha, nunca texto de PDFs, resposta ou log."""
    value=str(status or "").lower()
    if "http error 500" in value:return "OLLAMA_HTTP500"
    if "http error 400" in value:return "OLLAMA_HTTP400"
    if "timed out" in value or "timeout" in value:return "OLLAMA_TIMEOUT"
    if "referências válidas" in value:return "REFERENCIAS_INVALIDAS"
    if "expecting value" in value or "unterminated string" in value:return "JSON_INVALIDO"
    if "resposta ia inesperada" in value:return "FORMATO_INCORRETO"
    if "não configurada" in value:return "MODELO_NAO_CONFIGURADO"
    if "não autorizada" in value:return "URL_MODELO_INVALIDA"
    if "nenhum trecho" in value:return "SEM_EVIDENCIAS"
    return "FALHA_OU_RESPOSTA_SEM_SINTESE"

def real_candidate_test(library_source):
    """Teste real por Ollama local. Retorna (sucesso, categoria sanitizada)."""
    sys.path.insert(0,str(ROOT/"scripts"))
    import bi_knowledge_library as lib
    start,end=function_range(library_source,"interpret_for_model")
    namespace=dict(vars(lib))
    exec(compile(library_source[start:end],str(LIBRARY),"exec"),namespace)
    outcome=namespace["interpret_for_model"]({
        "project_id":PROJECT,"question":QUESTION,"search_query":"capag"
    })
    if outcome.get("ai_enabled") is not True:
        return (False,_status_code(outcome.get("status")))
    result=outcome.get("interpretation") or {}
    answer=result.get("explicacao")
    references=result.get("referencias")
    if not isinstance(answer,str) or len(answer.strip())<25:
        return (False,"EXPLICACAO_VAZIA_OU_CURTA")
    if not isinstance(references,list) or not references:
        return (False,"SEM_REFERENCIAS")
    if not all(str(x).isdigit() and 1<=int(x)<=2 for x in references):
        return (False,"REFERENCIAS_FORA_DAS_FONTES")
    if len(outcome.get("evidence") or [])<1:
        return (False,"SEM_EVIDENCIAS")
    return (True,"SINTESE_VALIDA")

def write_atomic(path,content,mode):
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".rag-full-question-",delete=False) as out:
        temp=Path(out.name)
        out.write(content);out.flush();os.fsync(out.fileno())
    try:
        os.chmod(temp,mode)
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

def restart_api(original):
    if not STARTER.is_file() or STARTER.is_symlink():
        raise RuntimeError("STARTER_INSEGURO")
    if original is not None:
        if processes()!=[original]:
            raise RuntimeError("PROCESSO_API_MUDOU")
        os.kill(original,signal.SIGTERM)
        for i in range(65):
            if original not in processes():break
            time.sleep(.2)
        else:raise RuntimeError("API_ANTERIOR_NAO_ENCERROU")
    result=subprocess.run(["bash",str(STARTER)],cwd=ROOT,capture_output=True,text=True,timeout=80,check=False)
    if result.returncode!=0:raise RuntimeError("REINICIO_SERVICOS_FALHOU")
    if not (http_ok(8505,"/api/overview") and http_ok(8506,"/") and http_ok(8506,"/api/overview")):
        raise RuntimeError("SERVICOS_INDISPONIVEIS_APOS_REINICIO")

def main():
    print("RAG_PERGUNTA_INTEGRAL_INSTALADOR_SEGURO",flush=True)
    if not (ROOT/".git").is_dir():
        raise RuntimeError("CHECKOUT_DESCONHECIDO")
    if not (http_ok(8505,"/api/overview") and http_ok(8506,"/")):
        raise RuntimeError("SERVICOS_FORA_DO_AR")
    ps=processes()
    if len(ps)!=1:raise RuntimeError("PROCESSO_API_AMBIGUO")
    original_pid=ps[0]
    config=model_env(original_pid)
    old={}
    mode={}
    proposal={}
    for path in (MEMORY,LIBRARY):
        old[path],mode[path]=module_bytes(path)
    try:
        proposal[MEMORY]=patch_memory(old[MEMORY].decode("utf-8")).encode("utf-8")
        # A biblioteca só será selecionada após teste real de cada perfil.
        proposal[LIBRARY]=b""
    except UnicodeError as exc:
        raise RuntimeError("CODIGO_LOCAL_NAO_UTF8") from exc
    os.environ["BI_KNOWLEDGE_OLLAMA_MODEL"]=config["BI_KNOWLEDGE_OLLAMA_MODEL"]
    os.environ["BI_KNOWLEDGE_OLLAMA_URL"]=config["BI_KNOWLEDGE_OLLAMA_URL"] or "http://127.0.0.1:11434"
    selected=None
    for profile in PROFILES:
        name=profile[0]
        print("TESTE_OLLAMA_PERFIL="+name,flush=True)
        alternative=patch_library(old[LIBRARY].decode("utf-8"),profile)
        try:
            success,reason=real_candidate_test(alternative)
        except Exception:
            success,reason=False,"ERRO_INTERNO_DO_CANDIDATO"
        print("TESTE_OLLAMA_RESULTADO="+reason,flush=True)
        if success:
            selected=name
            proposal[LIBRARY]=alternative.encode("utf-8")
            break
    if selected is None:
        print("BLOCKED: NENHUM_PERFIL_PRODUZIU_SINTESE_REFERENCIADA; SEM_ALTERACOES",flush=True)
        return 2
    print("TESTE_OLLAMA_PERGUNTA_INTEGRAL=SINTESE_VALIDADA | PERFIL="+selected,flush=True)
    for path in old:
        if path.read_bytes()!=old[path]:
            raise RuntimeError("CODIGO_MUDOU_DURANTE_TESTE")
    if processes()!=[original_pid]:
        raise RuntimeError("API_MUDOU_DURANTE_TESTE")
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    backup=BACKUPS/("rag-full-question-"+stamp+"-"+sha(old[MEMORY])[:8])
    backup.mkdir(parents=True,exist_ok=False,mode=0o700)
    manifest={"state":"prepared","files":{}}
    for path in old:
        (backup/path.name).write_bytes(old[path])
        manifest["files"][path.name]={"old":sha(old[path]),"new":sha(proposal[path])}
    (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
    written=[]
    try:
        for path in (LIBRARY,MEMORY):
            if path.read_bytes()!=old[path]:
                raise RuntimeError("CODIGO_MUDOU_ANTES_DE_GRAVAR")
            write_atomic(path,proposal[path],mode[path])
            written.append(path)
        restart_api(original_pid)
        manifest["state"]="verified"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        print("RAG_PERGUNTA_INTEGRAL_APLICADO | PERFIL="+selected+" | API_8505=OK | REACT_8506=OK",flush=True)
        print("BACKUP="+str(backup.relative_to(ROOT)),flush=True)
        print("TESTAR: Conhecimento > Conversar com o conhecimento",flush=True)
        return 0
    except BaseException:
        for path in reversed(written):
            if path.read_bytes()==proposal[path]:
                write_atomic(path,old[path],mode[path])
        manifest["state"]="rolled_back"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        try:
            ps=processes()
            if len(ps)==1 and ps[0]!=original_pid:
                restart_api(ps[0])
            elif not ps:
                subprocess.run(["bash",str(STARTER)],cwd=ROOT,capture_output=True,text=True,timeout=75,check=False)
        except Exception:
            print("AVISO: verificar API 8505 apos reversao",flush=True)
        raise

if __name__=="__main__":
    try:raise SystemExit(main())
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as exc:
        print("BLOCKED: "+str(exc).splitlines()[0][:140],flush=True)
        raise SystemExit(2)
