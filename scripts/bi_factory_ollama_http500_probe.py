#!/usr/bin/env python3
"""Diagnóstico Ollama HTTP 500 com sondagem mínima, sem alterar aplicação.

Usar via git show ...:scripts/bi_factory_ollama_http500_probe.py | python3 -u -
Nunca imprime prompts, PDFs, credenciais ou conteúdo bruto de logs/resposta.
Conecta APENAS a 127.0.0.1:11434. Não escreve em disco.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT=Path("/workspaces/bi-factory-seppe")
OLLAMA="http://127.0.0.1:11434"
LOG=Path("/tmp/bi-factory-seppe-logs/ollama-11434.log")
MEMORY=Path("/sys/fs/cgroup")
ALLOWED_MODEL="qwen3:1.7b"


def classify(message):
    """Somente categorias genéricas; nunca retornar texto do servidor."""
    s=str(message or "").lower()
    if re.search(r"model requires more .*memory|not enough memory|insufficient memory|memory allocation failed|out of memory|oom.?kill|cannot allocate memory|failed to allocate|ggml.*alloc",s):
        return "MEMORIA_INSUFICIENTE"
    if re.search(r"runner.*unexpectedly stopped|runner.*terminated|runner.*crash|signal: killed|exit status (137|9)|killed process",s):
        return "PROCESSO_DO_MODELO_ENCERROU"
    if re.search(r"timeout|timed out",s):
        return "TEMPO_EXCEDIDO"
    if re.search(r"model .* not found|model .* does not exist",s):
        return "MODELO_AUSENTE"
    if re.search(r"invalid.*option|unknown parameter|unsupported",s):
        return "PARAMETRO_NAO_SUPORTADO"
    if re.search(r"500\b",s):
        return "ERRO_INTERNO_SEM_CAUSA_EXPLICITA"
    return "NAO_IDENTIFICADO"


def cgroup_memory():
    out={}
    for name in ("memory.max","memory.current"):
        try:
            raw=(MEMORY/name).read_text().strip()
            out[name.replace(".","_")]=(int(raw)//1048576 if raw!="max" else "ILIMITADA")
        except (OSError,ValueError):
            out[name.replace(".","_")]="INDISPONIVEL"
    try:
        lines=(MEMORY/"memory.events").read_text().splitlines()
        counts=dict(line.split() for line in lines if len(line.split())==2)
        out["oom_kill"]=int(counts.get("oom_kill","0"))
        out["oom"]=int(counts.get("oom","0"))
    except (OSError,ValueError):
        out["oom_kill"]="INDISPONIVEL"
        out["oom"]="INDISPONIVEL"
    return out


def log_reason():
    if not LOG.is_file() or LOG.is_symlink():
        return "LOG_INDISPONIVEL"
    try:
        with LOG.open("rb") as reader:
            reader.seek(0,2)
            size=reader.tell()
            reader.seek(max(0,size-120000))
            last=reader.read().decode("utf-8","replace")
    except OSError:
        return "LOG_INDISPONIVEL"
    candidates=[
        (r"model requires more .*memory|not enough memory|out of memory|failed to allocate|cannot allocate memory|oom.kill","MEMORIA_INSUFICIENTE"),
        (r"runner.*(unexpectedly stopped|terminated|exit status|crash)|signal: killed|exit status 137","PROCESSO_DO_MODELO_ENCERROU"),
        (r"panic:|fatal error:|SIGABRT|SIGSEGV","FALHA_INTERNA_DO_RUNNER"),
        (r"failed to load model","FALHA_AO_CARREGAR_MODELO"),
    ]
    for regex,name in candidates:
        if re.search(regex,last,re.IGNORECASE):
            return name
    return "SEM_CAUSA_IDENTIFICADA_NO_LOG"


def short_probe():
    # Pergunta artificial: nenhum PDF/conceito privado é transmitido nesta sonda.
    payload={
      "model":ALLOWED_MODEL,
      "stream":False,
      "format":"json",
      "think":False,
      "options":{"num_ctx":1024,"num_predict":64,"temperature":0},
      "prompt":'Retorne apenas JSON com "ok": true. Sem outros textos.'
    }
    data=json.dumps(payload).encode("utf-8")
    req=Request(OLLAMA+"/api/generate",data=data,method="POST",
                headers={"Content-Type":"application/json"})
    try:
        with urlopen(req,timeout=100) as response:
            raw=response.read(100000)
        obj=json.loads(raw)
        if not isinstance(obj,dict):
            return ("RESPOSTA_HTTP_INVALIDA","NAO_IDENTIFICADO")
        if obj.get("error"):
            return ("ERRO_NO_CORPO","%s"%classify(obj["error"]))
        reply=obj.get("response","")
        try:
            parsed=json.loads(reply)
        except (TypeError,ValueError):
            return ("JSON_DA_RESPOSTA_INVALIDO","NAO_IDENTIFICADO")
        if isinstance(parsed,dict) and parsed.get("ok") is True:
            return ("SUCESSO","OK")
        return ("JSON_SEM_OK","NAO_IDENTIFICADO")
    except HTTPError as e:
        status=e.code
        try:
            raw=e.read(4096)
            data=json.loads(raw)
            reason=classify(data.get("error") if isinstance(data,dict) else "")
        except (OSError,ValueError,TypeError):
            reason="NAO_IDENTIFICADO"
        return ("HTTP_"+str(status),reason)
    except TimeoutError:
        return ("TIMEOUT","TEMPO_EXCEDIDO")
    except (OSError,URLError) as e:
        return ("FALHA_DE_REDE",classify(str(e)))
    except (TypeError,ValueError):
        return ("JSON_HTTP_INVALIDO","NAO_IDENTIFICADO")


def main():
    if not (ROOT/".git").is_dir():
        print("BLOCKED=CHECKOUT_NAO_LOCALIZADO")
        return 2
    print("SONDA_OLLAMA_HTTP500_SOMENTE_LEITURA",flush=True)
    mem=cgroup_memory()
    print("MEMORIA_LIMITE_MIB="+str(mem["memory_max"]),flush=True)
    print("MEMORIA_EM_USO_MIB="+str(mem["memory_current"]),flush=True)
    print("OOM_KILL_DESDE_INICIO="+str(mem["oom_kill"]),flush=True)
    print("INDICIO_LOG_OLLAMA="+log_reason(),flush=True)
    try:
        with urlopen(OLLAMA+"/api/tags",timeout=5) as reply:
            j=json.loads(reply.read(100000))
        names={x.get("name") for x in j.get("models",[]) if isinstance(x,dict)}
        print("MODELO_DISPONIVEL="+("SIM" if ALLOWED_MODEL in names else "NAO"),flush=True)
        if ALLOWED_MODEL not in names:
            return 2
    except (OSError,ValueError,KeyError):
        print("OLLAMA_API_TAGS=INDISPONIVEL",flush=True)
        return 2
    print("SONDA_CURTA=EXECUTANDO_GERACAO_LOCAL",flush=True)
    status,reason=short_probe()
    print("SONDA_CURTA="+status,flush=True)
    print("CAUSA_CURTA="+reason,flush=True)
    print("INDICIO_LOG_APOS_SONDA="+log_reason(),flush=True)
    end=cgroup_memory()
    print("OOM_KILL_APOS_SONDA="+str(end["oom_kill"]),flush=True)
    if isinstance(mem["oom_kill"],int) and isinstance(end["oom_kill"],int):
        print("OOM_KILL_NOVOS="+str(max(0,end["oom_kill"]-mem["oom_kill"])),flush=True)
    print("CONCLUSAO="+("MODELO_FUNCIONA_EM_CONTEXTO_CURTO" if status=="SUCESSO"
                        else "MODELO_FALHOU_MESMO_EM_CONTEXTO_CURTO"),flush=True)
    return 0 if status=="SUCESSO" else 2


if __name__=="__main__":
    raise SystemExit(main())
