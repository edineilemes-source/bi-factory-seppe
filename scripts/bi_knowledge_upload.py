"""Bounded, project-local upload sessions; no network services or external storage."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
from uuid import uuid4
import bi_factory_projects as projects

CHUNK=1024*1024
TTL=24*3600
MAX_SESSIONS=4

def root(pid):
    projects.get(pid)
    return projects.DIR/pid/"upload-staging"

def session(pid,sid):
    if not isinstance(sid,str) or not re.fullmatch(r"[0-9a-f]{32}",sid):
        raise ValueError("Identificador de envio inválido")
    folder=root(pid)/sid
    meta=projects._read(folder/"session.json",None)
    if not isinstance(meta,dict) or meta.get("project_id")!=pid:
        raise ValueError("Sessão de envio não encontrada")
    return folder,meta

def start(pid,data):
    if not isinstance(data,dict) or data.get("project_id")!=pid:raise ValueError("Projeto inconsistente")
    size=data.get("size_bytes")
    if type(size) is not int or not 0<size<=projects.MAX_SOURCE:raise ValueError("Arquivo vazio ou acima de 100 MB")
    name=data.get("filename")
    if not isinstance(name,str) or not 1<=len(name)<=180 or "/" in name or "\\" in name or Path(name).suffix.lower() not in projects.VALID_SOURCE:
        raise ValueError("Nome ou formato inválido")
    with projects.LOCK:
        directory=root(pid);directory.mkdir(parents=True,exist_ok=True)
        for folder in directory.iterdir():
            if folder.is_dir() and not folder.is_symlink() and re.fullmatch(r"[0-9a-f]{32}",folder.name) and time.time()-folder.stat().st_mtime>TTL:
                shutil.rmtree(folder)
        if sum(x.is_dir() for x in directory.iterdir())>=MAX_SESSIONS:raise ValueError("Há envios pendentes demais; aguarde ou cancele")
        sid=uuid4().hex;folder=directory/sid;folder.mkdir(mode=0o700)
        meta={**data,"size_bytes":size,"received":0}
        try:projects._write(folder/"session.json",meta)
        except Exception:shutil.rmtree(folder);raise
        return {"session_id":sid,"chunk_size":CHUNK,"received":0}

def append(pid,sid,offset,raw,digest):
    if type(offset) is not int or offset<0 or not 0<len(raw)<=CHUNK:raise ValueError("Bloco inválido")
    if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest) or hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("Integridade do bloco divergente")
    with projects.LOCK:
        folder,meta=session(pid,sid)
        target=folder/"original.part"
        actual=target.stat().st_size if target.exists() else 0
        if offset%CHUNK or offset+len(raw)>meta["size_bytes"] or len(raw)!=min(CHUNK,meta["size_bytes"]-offset):
            raise ValueError("Posição ou tamanho do bloco inválido")
        if offset<actual:
            with target.open("rb") as stream:
                stream.seek(offset)
                if stream.read(len(raw))!=raw:raise ValueError("Bloco repetido divergente")
        elif offset==actual:
            try:
                with target.open("ab") as stream:
                    stream.write(raw);stream.flush();os.fsync(stream.fileno())
            except Exception:
                if target.exists():
                    with target.open("r+b") as stream:stream.truncate(actual)
                raise
        else:raise ValueError("Bloco fora de sequência")
        os.utime(folder,None)
        return {"received":target.stat().st_size}

def finish(pid,sid):
    with projects.LOCK:
        folder,meta=session(pid,sid)
        target=folder/"original.part"
        if not target.is_file() or target.stat().st_size!=meta["size_bytes"]:raise ValueError("Envio ainda incompleto")
        # One bounded read at finalization; existing validation and SHA catalog
        # are shared with the legacy upload path.
        result=projects.upload_bytes(meta,target.read_bytes(),reuse=True)
        shutil.rmtree(folder)
        return result

def cancel(pid,sid):
    with projects.LOCK:
        folder,_=session(pid,sid)
        shutil.rmtree(folder)
    return {"ok":True}

def dispatch(handler,method):
    parts=handler.path.split("?")[0].strip("/").split("/")
    if len(parts)<4 or parts[:2]!=["api","projects"] or parts[3]!="document-upload":return False
    pid=parts[2]
    try:
        if method!="POST":raise ValueError("Método de envio inválido")
        size=int(handler.headers.get("Content-Length") or "0")
        if len(parts)==6 and parts[5]=="chunk":
            if not 0<size<=CHUNK:
                handler.close_connection=True
                handler._analytics_send({"error":"Bloco acima de 1 MiB ou vazio"},413);return True
            raw=handler.rfile.read(size)
            if len(raw)!=size:raise ValueError("Bloco incompleto")
            result=append(pid,parts[4],int(handler.headers.get("X-Upload-Offset","-1")),raw,handler.headers.get("X-Chunk-SHA256",""))
        else:
            if not 0<size<=16384:raise ValueError("Metadados de envio inválidos")
            data=json.loads(handler.rfile.read(size))
            if not isinstance(data,dict) or data.get("project_id")!=pid:raise ValueError("Projeto inconsistente")
            if len(parts)==5 and parts[4]=="start":result=start(pid,data)
            elif len(parts)==6 and parts[5]=="finish":
                result=finish(pid,parts[4])
                # The original is already committed; auto-acquisition must
                # not turn a successful upload into a failed transaction.
                try:
                    import bi_knowledge_integrated
                    bi_knowledge_integrated.notify_documents(pid)
                except Exception:
                    import logging
                    logging.exception("Notificação de documento após envio")
            elif len(parts)==6 and parts[5]=="cancel":result=cancel(pid,parts[4])
            else:raise ValueError("Operação de envio desconhecida")
        handler._analytics_send(result,200)
    except (ValueError,TypeError,KeyError,OSError) as exc:
        handler._analytics_send({"error":str(exc)[:240]},400)
    except Exception:
        import logging
        logging.exception("Falha no envio de documento")
        handler._analytics_send({"error":"Falha interna no envio"},500)
    return True
