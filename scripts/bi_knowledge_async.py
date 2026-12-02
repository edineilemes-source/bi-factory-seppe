"""Consultas longas aos PDFs por job efêmero em memória; não grava documentos.

A inferência CPU pode superar timeouts HTTP do túnel Codespaces. O POST somente
agenda; GETs rápidos informam o resultado. O trabalho real permanece na API
local, sem serviço externo ou acesso a dados de outros projetos.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from time import monotonic
from uuid import uuid4
import logging
import re
import json

import bi_factory_projects as projects
import bi_knowledge_memory as memory

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bi-knowledge-cpu")
_LOCK = Lock()
_JOBS: dict[str, dict] = {}
MAX_QUEUED = 5
RETAIN_SECONDS = 600


def _cleanup(now):
    # Jobs terminados expiram; nunca descartar trabalhos ainda em processamento.
    for key, item in list(_JOBS.items()):
        if item["future"].done() and now - item["created"] > RETAIN_SECONDS:
            _JOBS.pop(key, None)


def submit(payload):
    if not isinstance(payload, dict):
        raise ValueError("Solicitação de conhecimento inválida")
    pid = payload.get("project_id")
    projects.get(pid)
    question = payload.get("question")
    if not isinstance(question, str) or not 3 <= len(question.strip()) <= 240:
        raise ValueError("Escreva uma pergunta entre 3 e 240 caracteres")
    question = question.strip()
    with _LOCK:
        now = monotonic()
        _cleanup(now)
        if sum(not x["future"].done() for x in _JOBS.values()) >= MAX_QUEUED:
            raise ValueError("A IA está processando outras perguntas. Tente novamente após concluir.")
        # Envia somente os parâmetros do projeto para a consulta existente.
        job_id = uuid4().hex
        future = _EXECUTOR.submit(memory.ask_question, {
            "project_id": pid, "question": question
        })
        _JOBS[job_id] = {"project_id": pid, "future": future, "created": now}
    return {"status": "queued", "job_id": job_id, "retry_after_ms": 2000}


def status(project_id, job_id):
    projects.get(project_id)
    if not isinstance(job_id, str) or not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise ValueError("Identificador da consulta inválido")
    with _LOCK:
        now = monotonic()
        _cleanup(now)
        job = _JOBS.get(job_id)
        if job is None:
            return {"status": "expired", "message": "Consulta não encontrada ou expirada."}
        if job["project_id"] != project_id:
            # Não informar existência de trabalho pertencente a outro projeto.
            return {"status": "expired", "message": "Consulta não encontrada ou expirada."}
        future = job["future"]
    if not future.done():
        return {"status": "processing", "retry_after_ms": 2000}
    try:
        result = future.result()
        if not isinstance(result, dict):
            raise TypeError("Retorno inválido do mecanismo de conhecimento")
    except Exception:
        logging.exception("Falha na consulta de conhecimento em segundo plano")
        return {"status": "failed", "message":
                "A consulta falhou na API local. Confira o log api-8505.log."}
    return {"status": "completed", "result": result}


def dispatch_request(handler, method):
    """Trata apenas as duas rotas de jobs, sem interferir nas rotas antigas.

    Retorna False para quaisquer outras operações. O processamento lento fica
    na fila local; o servidor HTTP retorna imediatamente ao navegador.
    """
    path = handler.path.split("?", 1)[0]
    parts = path.strip("/").split("/")
    if len(parts) < 4 or parts[:2] != ["api", "projects"] or parts[3] != "ask-knowledge-jobs":
        return False
    if not ((method == "POST" and len(parts) == 4) or
            (method == "GET" and len(parts) == 5)):
        return False
    try:
        pid = parts[2]
        if method == "GET":
            result = status(pid, parts[4])
        else:
            raw_length = handler.headers.get("Content-Length", "")
            length = int(raw_length)
            if length < 1 or length > 4096:
                raise ValueError("Tamanho da pergunta inválido")
            body = json.loads(handler.rfile.read(length))
            if not isinstance(body, dict) or body.get("project_id") != pid:
                raise ValueError("Projeto da pergunta inconsistente")
            result = submit(body)
        handler._analytics_send(result, 200)
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
        handler._analytics_send({"error": str(exc)}, 400)
    except Exception:
        logging.exception("Falha na rota assíncrona de conhecimento")
        handler._analytics_send({"error": "Falha interna na consulta aos PDFs"}, 500)
    return True
