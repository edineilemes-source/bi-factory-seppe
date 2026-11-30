#!/usr/bin/env python3
"""Diagnóstico somente-leitura da IA local do BI Factory SEPPE (Codespaces).

Executa: python3 scripts/diagnosticar_ia_codespaces.py
Nunca instala modelos, escreve arquivos, inicia/para processos ou altera PDFs.
A verificação ponta a ponta usa a rota de interpretação, que não grava dados.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

PROJECT = "pmcg-financas-publicas"
API_URL = "http://127.0.0.1:8505"
OLLAMA_DEFAULT = "http://127.0.0.1:11434"
ROOT = Path("/workspaces/bi-factory-seppe")


def query(url, body=None, timeout=4):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = Request(url, data=data,
                  headers={"Content-Type": "application/json"} if data is not None else {},
                  method="POST" if data is not None else "GET")
    try:
        with urlopen(req, timeout=timeout) as resp:
            parsed = json.loads(resp.read(160000).decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {"_error": "Resposta não é objeto JSON"}
    except HTTPError as exc:
        return {"_error": "HTTP " + str(exc.code)}
    except (URLError, socket.timeout, TimeoutError, OSError, ValueError) as exc:
        return {"_error": type(exc).__name__ + ": " + str(exc)[:150]}


def safe_ollama_address(url):
    try:
        value = urlsplit(url)
        return (value.scheme == "http" and value.hostname in ("127.0.0.1", "localhost")
                and value.port == 11434 and not value.username and not value.password
                and value.path in ("", "/") and not value.query and not value.fragment)
    except ValueError:
        return False


def backend_process_environments(root=ROOT):
    """Consulta somente duas variáveis dos processos Python da API local."""
    results=[]
    proc=Path("/proc")
    if not proc.is_dir():
        return results
    for item in proc.iterdir():
        if not item.name.isdigit():
            continue
        try:
            cmd=(item/"cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
            if "scripts/serve_bi_factory_api.py" not in cmd:
                continue
            if (item/"cwd").resolve()!=root:
                continue
        except (OSError,PermissionError,ValueError):
            continue
        try:
            environ=(item/"environ").read_bytes()
            vars={}
            for value in environ.split(b"\0"):
                if value.startswith(b"BI_KNOWLEDGE_OLLAMA_MODEL="):
                    vars["BI_KNOWLEDGE_OLLAMA_MODEL"]=value.split(b"=",1)[1].decode("utf-8","replace")
                elif value.startswith(b"BI_KNOWLEDGE_OLLAMA_URL="):
                    vars["BI_KNOWLEDGE_OLLAMA_URL"]=value.split(b"=",1)[1].decode("utf-8","replace")
            results.append({"pid":int(item.name),"variables":vars,"readable":True})
        except (OSError,PermissionError,ValueError):
            # Só relata o processo quando o caminho da API foi confirmado.
            results.append({"pid":int(item.name),"variables":{},"readable":False})
    return results


def probe():
    status={"working_directory":str(Path.cwd()),
            "binary_available":shutil.which("ollama") is not None}
    api=query(API_URL+"/api/projects/"+PROJECT+"/knowledge-memory",timeout=5)
    status["api_knowledge"]=api
    processes=backend_process_environments()
    status["api_processes"]=processes
    shell_model=os.environ.get("BI_KNOWLEDGE_OLLAMA_MODEL","").strip()
    shell_url=os.environ.get("BI_KNOWLEDGE_OLLAMA_URL",OLLAMA_DEFAULT)
    status["shell_model"]=shell_model
    readable=[p for p in processes if p["readable"]]
    if len(processes)==1 and len(readable)==1:
        vars=readable[0]["variables"]
        model=vars.get("BI_KNOWLEDGE_OLLAMA_MODEL","").strip()
        base=vars.get("BI_KNOWLEDGE_OLLAMA_URL",OLLAMA_DEFAULT)
        origin="ambiente do processo da API 8505"
    else:
        model= shell_model
        base= shell_url
        origin="somente terminal atual (não prova configuração da API)"
    status.update({"configured_model":model,"server_url":base,
                   "configuration_origin":origin,
                   "process_verified":origin.startswith("ambiente")})
    if not safe_ollama_address(base):
        status["ollama"]={"_error":"Endereço Ollama rejeitado: somente http://127.0.0.1:11434"}
        status["generation"]={"_error":"Não testado: URL local não autorizada"}
        return status
    tags=query(base.rstrip("/")+"/api/tags",timeout=5)
    status["ollama"]=tags
    names=[]
    if not tags.get("_error"):
        for entry in tags.get("models",[]):
            if isinstance(entry,dict):
                names.append(str(entry.get("name") or entry.get("model") or ""))
    status["installed_models"]=[n for n in names if n]
    active=bool(model and (model in names or (":" not in model and model+":latest" in names)))
    status["model_installed"]=active
    if not tags.get("_error") and active:
        status["generation"]=query(base.rstrip("/")+"/api/generate",{
            "model":model,"stream":False,"format":"json",
            "think":False,"options":{"num_predict":80,"temperature":0},
            "prompt":("Responda exclusivamente JSON com duas chaves: "
                      "status contendo o texto OK e teste contendo a palavra funcionando.")},
            timeout=120)
    else:
        status["generation"]={"_error":
                              "Não executado: servidor indisponível, modelo não configurado ou não instalado"}
    if not api.get("_error") and api.get("indexed_documents",0)>0:
        interpretation=query(API_URL+"/api/projects/"+PROJECT+"/interpret",{
            "project_id":PROJECT,"question":"capag"},timeout=27)
        status["end_to_end"]={
            "status":interpretation.get("status",""),
            "ai_enabled":interpretation.get("ai_enabled",False),
            "evidence_count":len(interpretation.get("evidence",[])),
            "has_explanation":bool(
                (interpretation.get("interpretation") or {}).get("explicacao","")),
            "error":interpretation.get("_error","")}
    else:
        status["end_to_end"]={"skipped":
            "API de memória inacessível ou PDFs ainda não indexados; teste ponta a ponta indisponível"}
    return status


def report(s):
    print("=== DIAGNÓSTICO DE IA · BI FACTORY SEPPE · SOMENTE LEITURA ===")
    print("Codespaces:",s["working_directory"])
    print("Ollama (comando instalado):", "SIM" if s["binary_available"] else "NÃO/fora do PATH")
    a=s["api_knowledge"]
    print("API BI Factory 8505:", "RESPONDE" if not a.get("_error") else "NÃO CONFIRMADA: "+a["_error"])
    if not a.get("_error"):
        print("PDFs com texto indexado:",a.get("indexed_documents","desconhecido"),
              "/ PDFs pendentes:",a.get("pending_documents","desconhecido"))
    print("Processo API reconhecido:",len(s["api_processes"]),
          "| configuração lida do processo:", "SIM" if s["process_verified"] else "NÃO")
    print("Modelo configurado:",s["configured_model"] or "NENHUM")
    print("Origem da configuração:",s["configuration_origin"])
    ol=s["ollama"]
    print("Servidor Ollama 11434:", "RESPONDE" if not ol.get("_error") else "INDISPONÍVEL: "+ol["_error"])
    print("Modelos instalados:",", ".join(s.get("installed_models",[])) or "nenhum detectado")
    print("Modelo configurado encontrado:", "SIM" if s.get("model_installed") else "NÃO")
    generation=s["generation"]
    valid_response=False
    if generation.get("_error"):
        print("Geração real:", "NÃO CONFIRMADA:",generation["_error"])
    else:
        try:
            response=json.loads(generation.get("response",""))
            valid_response=(str(response.get("status","")).strip().upper()=="OK"
                            and "funcionando" in str(response.get("teste","")).lower())
        except (ValueError,TypeError,AttributeError):
            pass
        print("Geração real:", "FUNCIONOU" if valid_response
              else "RESPOSTA NÃO COMPROVADA (JSON ou conteúdo inesperado)")
    e=s.get("end_to_end",{})
    if e.get("skipped"):
        print("BI Factory → PDFs → IA:", "NÃO TESTADO:",e["skipped"])
    else:
        print("BI Factory → PDFs → IA:",
              "FUNCIONOU" if e.get("ai_enabled") and e.get("has_explanation")
              and e.get("evidence_count",0)>0 and not e.get("error")
              else "AINDA NÃO CONFIRMADO",
              "| fontes:",e.get("evidence_count",0),
              "| estado:",str(e.get("status") or e.get("error") or "sem resposta")[:150])
    print("--- CONCLUSÃO ---")
    if (s["process_verified"] and s.get("model_installed") and valid_response
            and e.get("ai_enabled") and e.get("has_explanation")
            and e.get("evidence_count",0)>0 and not e.get("error")):
        print("CONFIRMADO: modelo e integração com os PDFs funcionam neste Codespaces.")
    elif s.get("model_installed") and valid_response:
        print("PARCIAL: IA respondeu, mas integração BI Factory + PDFs ainda não comprovada.")
    elif not s["configured_model"]:
        print("NÃO CONFIGURADO: definir BI_KNOWLEDGE_OLLAMA_MODEL no processo da API e garantir o Ollama ativo.")
    elif not s.get("model_installed"):
        print("MODELO INDISPONÍVEL: conferir servidor, modelos instalados e o nome configurado.")
    else:
        print("INCONCLUSIVO: servidor/modelo detectado, mas falta prova de geração ou integração.")
    print("Nenhum PDF, dado ou configuração foi alterado.")


if __name__=="__main__":
    try:
        report(probe())
    except Exception as exc:
        print("Falha controlada do diagnóstico:",type(exc).__name__,str(exc)[:180])
        sys.exit(1)
