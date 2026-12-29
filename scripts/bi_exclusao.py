"""Excluir planilha, assunto ou cubo com tudo o que nasceu dele, e a lixeira do projeto.

GET  /api/projects/<pid>/exclusao?tipo=assunto|planilha|cubo&id=...   o que será excluído (não altera nada)
POST /api/projects/<pid>/exclusao                {"tipo","id","assinatura","confirm":true,"cubos":bool,"dicionario":bool,"documentos":[ids]}
GET  /api/projects/<pid>/lixeira                 itens excluídos
POST /api/projects/<pid>/lixeira/<item>/restaurar
POST /api/projects/<pid>/lixeira/<item>/apagar   {"confirm":true} sem volta

A cadeia: planilha → assunto(s) que a usam → cubos feitos com ela → cubos integrados que usam esses cubos.
Planilha usada por outro assunto ou projeto não é apagada. Excluir move tudo para a lixeira do projeto;
só "apagar" remove de vez (inclusive a análise guardada no banco).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sqlite3
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import bi_teach as teach

ITEM = re.compile(r"exc-[0-9a-f]{12}")


def _mods():
    import bi_factory_analytics_adapter as analytics
    import bi_factory_projects as projects
    import bi_knowledge_domains as dom
    from core.cube import builder
    return analytics, projects, dom, builder


def _lixeira(pid: str) -> Path:
    _a, projects, _d, _b = _mods()
    projects.get(pid)
    return projects.DIR / pid / "lixeira"


def _sessoes(pid: str) -> dict[str, dict]:
    return {x["id"]: teach.carregar(pid, x["id"]) for x in teach.listar(pid)}


def _cubos(pid: str) -> dict[str, dict]:
    builder = _mods()[3]
    return {c["id"]: builder.carregar(pid, c["id"]) for c in builder.listar(pid)}


def _planilhas_do_cubo(man: dict) -> set[str]:
    o = (man.get("source") or {}).get("origin")
    return {x.get("analysis_id") for x in o if isinstance(x, dict)} if isinstance(o, list) else set()


def _partes_do_integrado(man: dict) -> set[str]:
    i = man.get("integracao") or {}
    out = {x.get("id") for x in [i.get("principal"), i.get("ligado"), *(i.get("ligados") or [])] if isinstance(x, dict)}
    o = (man.get("source") or {}).get("origin")
    if isinstance(o, dict):
        out |= {o.get("principal"), o.get("ligado"), *(o.get("ligados") or [])}
    return out - {None}


def _documentos(pid: str) -> dict[str, str]:
    import bi_knowledge_library as lib
    return {d["id"]: d.get("title") or d.get("filename") or d["id"] for d in lib.list_library(pid)["documents"]
            if d.get("type") == "document" and not d.get("deleted_at")}


# ---------------------------------------------------------------- plano
def planejar(pid: str, tipo: str, alvo: str) -> dict:
    analytics, projects, dom, builder = _mods()
    projects.get(pid)
    ses, cubos, reg = _sessoes(pid), _cubos(pid), dom.load(pid)
    fontes = {s["analysis_id"]: s for s in reg["sources"]}
    s_del, f_del, c_del = set(), set(), set()
    if tipo == "assunto":
        if alvo not in ses:
            raise KeyError("Assunto não encontrado")
        s_del.add(alvo)
        f_del |= {o["analysis_id"] for o in ses[alvo].get("origem", [])}
    elif tipo == "planilha":
        if alvo not in fontes:
            raise KeyError("Planilha não encontrada neste projeto")
        f_del.add(alvo)
        s_del |= {i for i, s in ses.items() if alvo in {o["analysis_id"] for o in s.get("origem", [])}}
        for i in s_del:
            f_del |= {o["analysis_id"] for o in ses[i].get("origem", [])}
    elif tipo == "cubo":
        if alvo not in cubos:
            raise KeyError("Cubo não encontrado")
        c_del.add(alvo)
    else:
        raise ValueError("Tipo de exclusão inválido")
    # planilha que outro assunto ou outro projeto também usa fica
    mantidas = {}
    for i, s in ses.items():
        if i not in s_del:
            for o in s.get("origem", []):
                if o["analysis_id"] in f_del:
                    mantidas[o["analysis_id"]] = "usada também no assunto " + s["nome"]
    for p in projects.projects():
        if p["id"] != pid:
            for x in dom.load(p["id"])["sources"]:
                if x["analysis_id"] in f_del:
                    mantidas[x["analysis_id"]] = "usada também no projeto " + p["name"]
    f_del = {a for a in f_del if a in fontes and a not in mantidas}
    for cid, man in cubos.items():
        dono = man.get("teach_session")
        if dono in s_del or any((ses[i].get("cubo") or {}).get("id") == cid for i in s_del):
            c_del.add(cid)
        elif dono not in ses and _planilhas_do_cubo(man) & f_del:  # feito direto da planilha, sem assunto
            c_del.add(cid)
    # integrados que usam qualquer um deles, em cadeia
    integrados: set[str] = set()
    while True:
        novos = {cid for cid, man in cubos.items() if cid not in c_del | integrados and _partes_do_integrado(man) & (c_del | integrados)}
        if not novos:
            break
        integrados |= novos
    todos = c_del | integrados
    mem = teach.memoria(pid)
    campos = sorted(v.get("coluna") or k for k, v in mem["campos"].items() if v.get("sessao") in s_del)
    titulos = _documentos(pid) if s_del else {}
    usados = {d for i in s_del for d in (ses[i].get("contexto") or {}).get("documentos", [])}
    fora = {d for i, s in ses.items() if i not in s_del for d in (s.get("contexto") or {}).get("documentos", [])}
    import bi_factory_catalog as catalog
    produtos = [{"id": p["id"], "nome": p.get("name"), "cubo": p["cube_ref"].split("/")[1]} for p in catalog.read(catalog.REGISTRY)
                if str(p.get("cube_ref") or "").startswith(pid + "/") and p["cube_ref"].split("/")[1] in todos]
    did = {fontes[a]["domain_id"] for a in f_del}
    dominios = sorted(d for d in did if not any(s["domain_id"] == d and a not in f_del for a, s in fontes.items()))

    def cubo(cid):
        m = cubos[cid]
        return {"id": cid, "nome": m["name"], "status": m.get("status"), "linhas": (m.get("source") or {}).get("rows")}
    plano = {"tipo": tipo, "id": alvo,
             "nome": ses[alvo]["nome"] if tipo == "assunto" else fontes[alvo]["name"] if tipo == "planilha" else cubos[alvo]["name"],
             "assuntos": [{"id": i, "nome": ses[i]["nome"]} for i in sorted(s_del)],
             "planilhas": [{"id": a, "nome": fontes[a]["name"]} for a in sorted(f_del)],
             "planilhas_mantidas": [{"id": a, "nome": (fontes.get(a) or {}).get("name", a), "motivo": m} for a, m in sorted(mantidas.items())],
             "cubos": [cubo(c) for c in sorted(c_del)], "integrados": [cubo(c) for c in sorted(integrados)],
             "dicionario": campos, "documentos": [{"id": d, "nome": titulos[d]} for d in sorted(usados - fora) if d in titulos],
             "produtos": produtos, "dominios": dominios}
    base = {k: v for k, v in plano.items() if k != "documentos"}
    plano["assinatura"] = hashlib.sha256(json.dumps(base, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return plano


# ---------------------------------------------------------------- excluir
def _refazer_memoria(pid: str, fora: set[str]) -> dict:
    """Tira da memória o que veio dos assuntos excluídos. Se outro assunto aprovado tem a mesma coluna,
    volta a valer o entendimento dele. Devolve o que saiu, para a restauração."""
    mem = teach.memoria(pid)
    saiu = {"campos": {k: v for k, v in mem["campos"].items() if v.get("sessao") in fora},
            "contextos": [x for x in mem.get("contextos", []) if x.get("sessao") in fora]}
    aprovados = sorted((s for i, s in _sessoes(pid).items() if i not in fora and (s.get("catalogo") or {}).get("status") == "aprovado"),
                       key=lambda s: str(s["catalogo"].get("aprovado_em")))
    for k in saiu["campos"]:
        del mem["campos"][k]
        for s in aprovados:
            for c in s["catalogo"]["campos"]:
                if teach._norm(c["coluna"]) == k:
                    mem["campos"][k] = {x: c.get(x, "") for x in ("coluna", "nome_claro", "conceito", "definicao", "tipo", "dimensao")} | {"sessao": s["id"]}
    mem["contextos"] = [x for x in mem.get("contextos", []) if x.get("sessao") not in fora]
    teach._gravar(teach._pasta(pid) / "catalogo.json", mem)
    return saiu


def _caminhos(pid: str, item: Path, reg: dict) -> list[tuple[Path, Path]]:
    """(lugar ativo, lugar na lixeira) de tudo que o item guarda."""
    analytics, projects, _d, builder = _mods()
    return ([(builder.pasta(pid, c), item / "cubos" / c) for c in reg["cubos"]]
            + [(teach._pasta(pid) / f"{i}.json", item / "ensino" / f"{i}.json") for i in reg["sessoes"]]
            + [(analytics.RAW_DIRECTORY / a, item / "planilhas" / a) for a in reg["planilhas"]]
            + [(projects.DIR / pid / "domain-field-memory" / f"{d['id']}.json", item / "dicionario" / f"{d['id']}.json")
               for d in (reg["dominios"] if reg.get("com_dicionario") else [])])


def _mover(pares: list[tuple[Path, Path]]) -> None:
    feitos = []
    try:
        for de, para in pares:
            if not de.exists():
                continue
            if para.exists():
                raise ValueError(f"Já existe um arquivo no destino: {para.name}")
            para.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(de), str(para))
            feitos.append((de, para))
    except Exception:
        for de, para in reversed(feitos):
            shutil.move(str(para), str(de))
        raise


def excluir(pid: str, body: dict) -> dict:
    analytics, projects, dom, builder = _mods()
    if body.get("confirm") is not True:
        raise ValueError("Confirme a exclusão")
    with teach.LOCK, builder.LOCK, projects.LOCK:
        plano = planejar(pid, body.get("tipo"), body.get("id"))
        if body.get("assinatura") != plano["assinatura"]:
            raise ValueError("Algo mudou desde a conferência. Confira a lista de novo antes de excluir.")
        com_cubos = plano["tipo"] == "cubo" or body.get("cubos", True) is not False
        com_dic = body.get("dicionario", True) is not False
        docs = [d["id"] for d in plano["documentos"] if d["id"] in (body.get("documentos") or [])]
        s_del, f_del = {x["id"] for x in plano["assuntos"]}, {x["id"] for x in plano["planilhas"]}
        c_plano = [x["id"] for x in plano["cubos"]]
        c_del = [x["id"] for x in plano["cubos"] + plano["integrados"]] if com_cubos else []
        caminho_reg = dom.context(pid)[2]
        antes = dom.load(pid)
        reg = {"id": "exc-" + uuid.uuid4().hex[:12], "excluido_em": teach._agora(), "tipo": plano["tipo"], "nome": plano["nome"], "plano": plano,
               "cubos": c_del, "sessoes": sorted(s_del), "planilhas": sorted(f_del), "documentos": docs, "com_dicionario": com_dic,
               "fontes": [x for x in antes["sources"] if x["analysis_id"] in f_del],
               "dominios": [x for x in antes["domains"] if x["id"] in plano["dominios"]], "memoria": {"campos": {}, "contextos": []}, "ponteiros": {}}
        item = _lixeira(pid) / reg["id"]
        item.mkdir(parents=True)
        teach._gravar(item / "item.json", reg)
        pares = _caminhos(pid, item, reg)
        mem_antes = teach.memoria(pid)
        editados: dict[Path, dict] = {}
        try:
            if com_dic and s_del:
                reg["memoria"] = _refazer_memoria(pid, s_del)
            for i, s in _sessoes(pid).items():  # assunto que fica, mas perdeu o cubo
                if i not in s_del and (s.get("cubo") or {}).get("id") in c_del:
                    reg["ponteiros"][i] = s["cubo"]
                    editados[teach._pasta(pid) / f"{i}.json"] = json.loads(json.dumps(s))
                    s.pop("cubo")
                    teach._gravar(teach._pasta(pid) / f"{i}.json", s)
            if not com_cubos:
                for cid in c_plano:  # cubo mantido deixa de apontar para o assunto excluído
                    p = builder.pasta(pid, cid) / "manifest.json"
                    man = builder.carregar(pid, cid)
                    if man.get("teach_session") in s_del:
                        editados[p] = json.loads(json.dumps(man))
                        man.pop("teach_session")
                        builder._gravar_json(p, man)
            novo = json.loads(json.dumps(antes))
            novo["sources"] = [x for x in novo["sources"] if x["analysis_id"] not in f_del]
            novo["domains"] = [x for x in novo["domains"] if x["id"] not in plano["dominios"]]
            projects._write(caminho_reg, novo)
            teach._gravar(item / "item.json", reg)
            _mover(pares)
            for i in s_del:
                shutil.rmtree(teach._pasta(pid) / "pendentes" / i, ignore_errors=True)
        except Exception:  # nada pela metade: volta tudo e retira o item
            projects._write(caminho_reg, antes)
            teach._gravar(teach._pasta(pid) / "catalogo.json", mem_antes)
            for p, dados in editados.items():
                teach._gravar(p, dados)
            shutil.rmtree(item, ignore_errors=True)
            raise
    if docs:
        import bi_knowledge_library as lib
        for d in docs:
            lib.delete_document(pid, d)
    return resumo(reg)


# ---------------------------------------------------------------- lixeira
def resumo(reg: dict) -> dict:
    return {k: reg[k] for k in ("id", "excluido_em", "tipo", "nome")} | {
        "cubos": len(reg["cubos"]), "planilhas": len(reg["planilhas"]), "assuntos": len(reg["sessoes"]), "documentos": len(reg["documentos"])}


def lixeira(pid: str) -> list[dict]:
    out = [teach._ler(f, None) for f in _lixeira(pid).glob("exc-*/item.json")]
    return [resumo(r) for r in sorted((r for r in out if r), key=lambda r: r["excluido_em"], reverse=True)]


def planilhas_na_lixeira() -> set[str]:
    _a, projects, _d, _b = _mods()
    return {a for f in projects.DIR.glob("*/lixeira/exc-*/item.json") for a in (teach._ler(f, None) or {}).get("planilhas", [])}


def _item(pid: str, iid: str) -> tuple[Path, dict]:
    if not isinstance(iid, str) or not ITEM.fullmatch(iid):
        raise ValueError("Item da lixeira inválido")
    item = _lixeira(pid) / iid
    reg = teach._ler(item / "item.json", None)
    if reg is None:
        raise KeyError("Item não encontrado na lixeira")
    return item, reg


def restaurar(pid: str, iid: str) -> dict:
    analytics, projects, dom, builder = _mods()
    with teach.LOCK, builder.LOCK, projects.LOCK:
        item, reg = _item(pid, iid)
        _mover([(b, a) for a, b in _caminhos(pid, item, reg)])
        atual = dom.load(pid)
        ids, dids = {x["analysis_id"] for x in atual["sources"]}, {x["id"] for x in atual["domains"]}
        atual["domains"] += [x for x in reg["dominios"] if x["id"] not in dids]
        atual["sources"] += [x for x in reg["fontes"] if x["analysis_id"] not in ids]
        projects._write(dom.context(pid)[2], atual)
        if reg["memoria"]["campos"] or reg["memoria"]["contextos"]:
            mem = teach.memoria(pid)
            for k, v in reg["memoria"]["campos"].items():  # não passa por cima do que foi ensinado depois
                mem["campos"].setdefault(k, v)
            tem = {x.get("sessao") for x in mem.get("contextos", [])}
            mem["contextos"] = mem.get("contextos", []) + [x for x in reg["memoria"]["contextos"] if x.get("sessao") not in tem]
            teach._gravar(teach._pasta(pid) / "catalogo.json", mem)
        for i, ponteiro in reg["ponteiros"].items():
            try:
                s = teach.carregar(pid, i)
            except KeyError:
                continue
            if not s.get("cubo"):
                s["cubo"] = ponteiro
                teach._gravar(teach._pasta(pid) / f"{i}.json", s)
        shutil.rmtree(item)
    if reg["documentos"]:
        import bi_knowledge_library as lib
        for d in reg["documentos"]:
            lib.restore_document(pid, d)
    return resumo(reg)


def _apagar_analise(aid: str) -> None:
    """Remove do banco tudo o que pertence à análise; o que outra análise do mesmo arquivo usa fica."""
    analytics = _mods()[0]
    pasta = analytics.ROOT / "storage" / "working" / "prepared" / aid
    if pasta.is_dir() and not pasta.is_symlink():
        shutil.rmtree(pasta)
    if not analytics.DATABASE.is_file():
        return
    con = sqlite3.connect(analytics.DATABASE, timeout=30)
    try:
        r = con.execute("SELECT source_document_id FROM analyses WHERE analysis_id=?", (aid,)).fetchone()
        if not r:
            return
        tabelas = {t: {c[1] for c in con.execute(f'PRAGMA table_info("{t}")')} for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for t, cols in tabelas.items():
            if "analysis_id" in cols:
                con.execute(f'DELETE FROM "{t}" WHERE analysis_id=?', (aid,))
        if not con.execute("SELECT 1 FROM analyses WHERE source_document_id=?", r).fetchone():
            for t, cols in tabelas.items():
                if "source_document_id" in cols:
                    con.execute(f'DELETE FROM "{t}" WHERE source_document_id=?', r)
        con.commit()
    except sqlite3.OperationalError:
        con.rollback()
        raise ValueError("O banco de análises está ocupado; tente apagar de novo.") from None
    finally:
        con.close()


def apagar(pid: str, iid: str, body: dict) -> dict:
    if body.get("confirm") is not True:
        raise ValueError("Confirme que quer apagar de vez")
    with teach.LOCK:
        item, reg = _item(pid, iid)
        for a in reg["planilhas"]:
            _apagar_analise(a)
        shutil.rmtree(item)
    return resumo(reg)


# ---------------------------------------------------------------- HTTP
def dispatch(handler, method: str) -> bool:
    url = urlsplit(handler.path)
    parts = url.path.strip("/").split("/")
    if len(parts) < 4 or parts[:2] != ["api", "projects"] or parts[3] not in ("exclusao", "lixeira"):
        return False
    send, pid = handler._analytics_send, parts[2]

    def corpo():
        n = int(handler.headers.get("Content-Length") or 0)
        if n > 100_000:
            raise ValueError("Requisição grande demais")
        d = json.loads(handler.rfile.read(n) or b"{}") if n else {}
        if not isinstance(d, dict):
            raise ValueError("Corpo inválido")
        return d
    try:
        if parts[3] == "exclusao" and len(parts) == 4 and method == "GET":
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            send(planejar(pid, q.get("tipo"), q.get("id")))
        elif parts[3] == "exclusao" and len(parts) == 4 and method == "POST":
            send(excluir(pid, corpo()))
        elif parts[3] == "lixeira" and len(parts) == 4 and method == "GET":
            send({"itens": lixeira(pid)})
        elif parts[3] == "lixeira" and len(parts) == 6 and method == "POST" and parts[5] == "restaurar":
            corpo()
            send(restaurar(pid, parts[4]))
        elif parts[3] == "lixeira" and len(parts) == 6 and method == "POST" and parts[5] == "apagar":
            send(apagar(pid, parts[4], corpo()))
        else:
            send({"error": "Rota inexistente"}, 404)
    except KeyError as e:
        send({"error": str(e).strip("'\"")}, 404)
    except (ValueError, TypeError, OSError) as e:
        send({"error": str(e)[:300]}, 400)
    return True
