#!/usr/bin/env python3
"""Diagnostica a cadeia PDFs -> API -> Ollama de forma somente leitura.

Uso no Codespaces via git show REF:scripts/bi_factory_ollama_readonly_diagnostic.py | python3 -
Não grava dados, não altera configuração, não imprime documentos/tokens/cookies.
Somente acessa 127.0.0.1:8505 e 127.0.0.1:11434.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT=Path("/workspaces/bi-factory-seppe")
PID_PREFIX=b"BI_KNOWLEDGE_OLLAMA_"
PROJECT="pmcg-financas-publicas"


def _api_processes():
    matches=[]
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            raw=(p/"cmdline").read_bytes().replace(b"\0",b" ").decode("utf-8","replace")
            if "scripts/serve_bi_factory_api.py" not in raw:
                continue
            if (p/"cwd").resolve()!=ROOT:
                continue
            matches.append(p)
        except (OSError,ValueError):
            continue
    return matches


def _api_model(process):
    raw=(process/"environ").read_bytes()
    entries=raw.split(b"\0")
    config={}
    for name in (b"BI_KNOWLEDGE_OLLAMA_MODEL",b"BI_KNOWLEDGE_OLLAMA_URL"):
        prefix=name+b"="
        found=[x[len(prefix):].decode("utf-8","replace") for x in entries if x.startswith(prefix)]
        if len(found)>1:
            raise RuntimeError("VARIAVEL_DUPLICADA")
        config[name.decode()]=found[0] if found else ""
    return config


def _get_json(address,timeout=5):
    try:
        with urlopen(address,timeout=timeout) as resp:
            if resp.status!=200:
                return None
            return json.loads(resp.read(500_000))
    except (OSError,ValueError,HTTPError,URLError):
        return None


def _classified_reason(message):
    """Classifica status da biblioteca sem imprimir textos ou detalhes internos."""
    low=str(message).lower()
    if "timed out" in low or "timeout" in low:
        return "TIMEOUT_OLLAMA_CPU"
    if "ia local não configurada" in low:
        return "MODELO_NAO_CONFIGURADO"
    if "não autorizada" in low:
        return "ENDERECO_OLLAMA_NAO_AUTORIZADO"
    if "rascunho produzido" in low:
        return "GERACAO_OLLAMA_FUNCIONANDO"
    if "nenhum trecho" in low:
        return "SEM_TRECHOS_PARA_PERGUNTA"
    if "http error 500" in low:
        return "OLLAMA_HTTP_500"
    if "http error 404" in low:
        return "OLLAMA_HTTP_404"
    if "http error 400" in low:
        return "OLLAMA_HTTP_400"
    if "http error 503" in low:
        return "OLLAMA_HTTP_503"
    if "http error " in low:
        return "OLLAMA_ERRO_HTTP"
    if "expecting value: line 1 column 1" in low:
        return "OLLAMA_JSON_VAZIO_OU_INVALIDO"
    if ("unterminated string" in low or "expecting ',' delimiter" in low
            or "expecting property name" in low or "expecting ':' delimiter" in low):
        return "OLLAMA_JSON_TRUNCADO_OU_MALFORMADO"
    if "extra data:" in low or "invalid control character" in low:
        return "OLLAMA_JSON_MALFORMADO"
    if "referências válidas" in low:
        return "OLLAMA_REFERENCIAS_INVALIDAS"
    if "resposta ia inesperada" in low:
        return "OLLAMA_JSON_TIPO_INCORRETO"
    if "connection refused" in low:
        return "OLLAMA_CONEXAO_RECUSADA"
    if "remote end closed" in low or "connection reset" in low:
        return "OLLAMA_CONEXAO_INTERROMPIDA"
    if "ia local indisponível" in low:
        return "OLLAMA_FALHA_NAO_CLASSIFICADA"
    return "FALLBACK_DOCUMENTAL"


def main():
    if not (ROOT/".git").is_dir():
        raise RuntimeError("CHECKOUT_DESCONHECIDO")
    print("DIAGNOSTICO_IA_DOCUMENTAL_SOMENTE_LEITURA")
    api=_get_json("http://127.0.0.1:8505/api/overview")
    print("API_8505="+("OK" if isinstance(api,dict) else "INDISPONIVEL"))
    processes=_api_processes()
    print("PROCESSOS_API="+str(len(processes)))
    if len(processes)!=1:
        print("RESULTADO=API_AMBIGUA_OU_DESLIGADA")
        return 2
    try:
        config=_api_model(processes[0])
    except OSError:
        print("RESULTADO=SEM_PERMISSAO_PARA_VERIFICAR_CONFIGURACAO_DA_API")
        return 2
    model=config.get("BI_KNOWLEDGE_OLLAMA_MODEL","").strip()
    url=config.get("BI_KNOWLEDGE_OLLAMA_URL","").strip()
    print("MODELO_NA_API="+(model if model else "AUSENTE"))
    print("URL_LOCAL_NA_API="+("OK" if url in ("","http://127.0.0.1:11434","http://localhost:11434") else "DIVERGENTE"))
    tags=_get_json("http://127.0.0.1:11434/api/tags")
    print("OLLAMA_11434="+("OK" if isinstance(tags,dict) else "INDISPONIVEL"))
    if not isinstance(tags,dict):
        print("RESULTADO=OLLAMA_NAO_RESPONDE")
        return 2
    installed={str(x.get("name","")) for x in tags.get("models",[]) if isinstance(x,dict)}
    print("MODELO_INSTALADO="+("SIM" if model in installed else "NAO"))
    if not model:
        print("RESULTADO=CONFIGURACAO_DO_MODELO_AUSENTE_NA_API")
        return 2
    if model not in installed:
        print("RESULTADO=MODELO_CONFIGURADO_NAO_ESTA_DISPONIVEL")
        return 2
    if url not in ("","http://127.0.0.1:11434","http://localhost:11434"):
        print("RESULTADO=URL_OLLAMA_INCOMPATIVEL")
        return 2
    sys.path.insert(0,str(ROOT/"scripts"))
    # Executar a MESMA função local que alimenta a tela, sem gravar dados.
    # O conteúdo dos PDFs vai somente ao Ollama local; não é exibido nem enviado a terceiros.
    for key,value in config.items():
        if value:
            os.environ[key]=value
        else:
            os.environ.pop(key,None)
    import bi_knowledge_library as library
    try:
        outcome=library.interpret_for_model({"project_id":PROJECT,"question":"capag"})
        interpreted=outcome.get("interpretation") or {}
        explanation=str(interpreted.get("explicacao") or "").strip()
        synthesized=bool(outcome.get("ai_enabled") and explanation)
        reason=(_classified_reason(outcome.get("status","")) if not outcome.get("ai_enabled")
                else "GERACAO_OLLAMA_FUNCIONANDO" if synthesized
                else "IA_RETORNOU_JSON_SEM_EXPLICACAO")
        print("TRECHOS_RAG="+str(len(outcome.get("evidence",[]))))
        print("SINTESE_IA="+("SIM" if synthesized else "NAO"))
        print("RESULTADO="+reason)
        return 0 if synthesized else 2
    except Exception as exc:
        # Nunca vazar caminhos internos, documentos ou segredos.
        print("RESULTADO=ERRO_BIBLIOTECA_"+type(exc).__name__.upper())
        return 2


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except (OSError,RuntimeError,ValueError) as exc:
        print("BLOCKED:"+str(exc).splitlines()[0][:80])
        raise SystemExit(2)
