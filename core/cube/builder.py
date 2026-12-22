"""Construção, armazenamento e aprovação de cubos por projeto.

Um cubo é um manifesto (dimensões, hierarquias, medidas, origem) mais uma
tabela fato em SQLite (biblioteca padrão, sem dependência nova). O cubo nasce
com status "proposta"; só um cubo "aprovado" aparece para o Editor Visual,
porque medidas e fórmulas não podem ser publicadas automaticamente.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import packs, tempo
from .profile import chave, data_iso, ler_tabela, numero, perfil, propor

SCHEMA = "bi-factory-cube-v1"
ROOT = Path(__file__).resolve().parents[2]
PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,90}$")
CUBE_ID = re.compile(r"^cub-[a-f0-9]{12}$")
KEY = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
PAPEIS = {"dimensao", "tempo", "medida", "chave", "degenerada", "ignorar"}
LOCK = threading.RLock()
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def raiz() -> Path:
    return Path(os.environ.get("BI_FACTORY_CUBE_ROOT") or ROOT / "storage" / "working" / "projects")


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


def _pid(v: str) -> str:
    if not isinstance(v, str) or not PROJECT_ID.fullmatch(v):
        raise ValueError("Identificador de projeto inválido")
    return v


def _cid(v: str) -> str:
    if not isinstance(v, str) or not CUBE_ID.fullmatch(v):
        raise ValueError("Identificador de cubo inválido")
    return v


def pasta(project_id: str, cube_id: str | None = None) -> Path:
    base = raiz() / _pid(project_id) / "cubes"
    return base / _cid(cube_id) if cube_id else base


def _gravar_json(path: Path, valor) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cube-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(valor, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# ------------------------------------------------------------------ documentos
def _cpf_ok(d: str) -> bool:
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        s = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if (s * 10 % 11) % 10 != int(d[n]):
            return False
    return True


def _cnpj_ok(d: str) -> bool:
    if len(d) != 14 or d == d[0] * 14:
        return False
    pesos = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    for n in (12, 13):
        p = pesos if n == 12 else [6] + pesos
        r = sum(int(d[i]) * p[i] for i in range(n)) % 11
        if (0 if r < 2 else 11 - r) != int(d[n]):
            return False
    return True


def tipo_pessoa(v: str) -> str:
    d = re.sub(r"\D", "", str(v))
    if len(d) == 14 and _cnpj_ok(d):
        return "Pessoa jurídica"
    if len(d) == 11 and _cpf_ok(d):
        return "Pessoa física"
    if len(d) == 14 and d.startswith("000") and _cpf_ok(d[3:]):
        return "Pessoa física"
    return "Não identificado"


def mascarar(v: str) -> str:
    """LGPD: CPF nunca é gravado inteiro no cubo; CNPJ é dado público de empresa."""
    d = re.sub(r"\D", "", str(v))
    if tipo_pessoa(d) == "Pessoa física":
        c = d[-11:]
        return f"***.{c[3:6]}.{c[6:9]}-**"
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    return "***" if d else ""


# ------------------------------------------------------------------ proposta
PLANILHA = {".xlsx", ".xlsm"}
SEM_DATA = "(sem data)"


def _celula(v) -> str:
    import datetime as _dt
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Sim" if v else "Não"
    if isinstance(v, _dt.datetime):
        return v.date().isoformat() if (v.hour, v.minute, v.second) == (0, 0, 0) else v.isoformat(sep=" ")
    if isinstance(v, _dt.date):
        return v.isoformat()
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v)
    return str(v).strip()


def planilha_para_csv(arquivo: str, conteudo: bytes, aba: str | None = None) -> tuple[bytes, str]:
    """XLSX/XLSM -> CSV (;) da aba escolhida ou da maior aba. Cabeçalho = primeira
    linha com ao menos 2 nomes distintos. Datas viram ISO; números ficam com ponto."""
    import csv as _csv
    from python_calamine import CalamineWorkbook
    with CalamineWorkbook.from_filelike(io.BytesIO(conteudo)) as wb:
        nomes = wb.sheet_names
        if aba is not None and aba not in nomes:
            raise ValueError("Aba inexistente na planilha")
        if aba is None:
            aba = max(nomes, key=lambda n: wb.get_sheet_by_name(n).total_height)
        linhas = [[_celula(c) for c in r] for r in wb.get_sheet_by_name(aba).to_python(skip_empty_area=False)]
    ini = next((i for i, r in enumerate(linhas[:50])
                if len({c for c in r if c}) >= 2 and len([c for c in r if c]) == len({c for c in r if c})), None)
    if ini is None:
        raise ValueError(f"A aba {aba} não tem cabeçalho reconhecível")
    cab = linhas[ini]
    ult = max(i for i, c in enumerate(cab) if c) + 1
    buf = io.StringIO()
    w = _csv.writer(buf, delimiter=";")
    w.writerow(cab[:ult])
    for r in linhas[ini + 1:]:
        r = (r + [""] * ult)[:ult]
        if any(r):
            w.writerow(r)
    return buf.getvalue().encode("utf-8"), aba


def propor_cubo(project_id: str, nome: str, arquivo: str, conteudo: bytes, pack_id: str | None = None,
                aba: str | None = None, origem: dict | None = None) -> dict:
    """Guarda a fonte, perfila e devolve a proposta de mapeamento (status: proposta).
    Aceita CSV, XLSX e XLSM (planilhas convertidas para CSV da aba escolhida)."""
    if not conteudo:
        raise ValueError("Arquivo vazio")
    original_sha = hashlib.sha256(conteudo).hexdigest()
    if Path(arquivo).suffix.lower() in PLANILHA:
        conteudo, aba = planilha_para_csv(arquivo, conteudo, aba)
    else:
        aba = None
    if pack_id and pack_id not in packs.PACKS:
        raise ValueError("Pacote de domínio desconhecido")
    cube_id = "cub-" + uuid.uuid4().hex[:12]
    destino = pasta(project_id, cube_id)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "source.csv").write_bytes(conteudo)
    try:
        colunas, linhas = ler_tabela(destino / "source.csv")
        perf = perfil(colunas, linhas)
    except Exception:
        shutil.rmtree(destino, ignore_errors=True)
        raise
    proposta = propor(perf, len(linhas), pack_id)
    manifesto = {
        "schema": SCHEMA, "id": cube_id, "project_id": project_id,
        "name": (nome or Path(arquivo).stem)[:120], "status": "rascunho", "pack": pack_id or "generico",
        "created_at": _agora(),
        "source": {"file": Path(arquivo).name[:200], "sha256": original_sha, "sheet": aba,
                   "rows": len(linhas), "columns": len(colunas), **({"origin": origem} if origem else {})},
        "profile": _perfil_seguro(perf, proposta), "mapping": proposta,
        "dimensions": [], "measures": [], "hierarchies": [], "editor": {},
    }
    _gravar_json(destino / "manifest.json", manifesto)
    return manifesto


def _perfil_seguro(perf, proposta):
    """Não guarda amostras de colunas de documento (CPF) no manifesto."""
    sensiveis = {m["coluna"] for m in proposta if m["papel"] == "chave"}
    out = []
    for p in perf:
        q = dict(p)
        if p["coluna"] in sensiveis or p["documento_pct"] >= 50:
            q["amostras"] = [mascarar(a) for a in p["amostras"]]
        out.append(q)
    return out


# ------------------------------------------------------------------ construção
def _validar_mapa(mapa: list[dict], colunas: list[str]) -> list[dict]:
    if not isinstance(mapa, list) or not mapa:
        raise ValueError("Mapeamento ausente")
    vistos, out = set(), []
    for m in mapa:
        if not isinstance(m, dict) or m.get("coluna") not in colunas:
            raise ValueError("Mapeamento referencia coluna inexistente")
        papel = m.get("papel")
        if papel not in PAPEIS:
            raise ValueError(f"Papel inválido na coluna {m.get('coluna')}")
        if papel == "ignorar":
            continue
        k = str(m.get("key") or "")
        if not KEY.fullmatch(k) or k in vistos:
            raise ValueError(f"Chave inválida ou repetida: {k}")
        vistos.add(k)
        out.append({"coluna": m["coluna"], "key": k, "label": str(m.get("label") or m["coluna"])[:120],
                    "papel": papel, "conceito": m.get("conceito"), "editor": bool(m.get("editor")),
                    "confianca": m.get("confianca"), "motivo": str(m.get("motivo") or "")[:200],
                    "grupo": str(m.get("grupo") or "")[:80] or None,
                    "parte": m.get("parte") if m.get("parte") in ("codigo", "descricao", "data") else None})
    if not any(m["papel"] == "medida" for m in out):
        raise ValueError("Defina ao menos uma coluna como medida")
    return out


def construir(project_id: str, cube_id: str, mapa: list[dict] | None = None) -> dict:
    """Materializa o cubo a partir do mapeamento revisado. Resultado: status proposta."""
    with LOCK:
        dirc = pasta(project_id, cube_id)
        man = carregar(project_id, cube_id)
        colunas, linhas = ler_tabela(dirc / "source.csv")
        mapa = _validar_mapa(mapa if mapa is not None else man["mapping"], colunas)
        idx = {c: i for i, c in enumerate(colunas)}
        pack_id = man.get("pack", "generico")
        presentes = {m["conceito"] for m in mapa if m.get("conceito")}

        dims, medidas, cols_sql, extratores, avisos, compostas = [], [], [], [], [], []

        def add_tempo(k, rotulo, origem, iso, colunas_origem=None):
            extratores.extend([iso, lambda r: iso(r)[:4] or SEM_DATA,
                               lambda r: (lambda v: v[:7] if len(v) >= 7 else SEM_DATA)(iso(r))])
            cols_sql.extend([(k, "TEXT"), (k + "_ano", "TEXT"), (k + "_mes", "TEXT")])
            extra = {"sources": colunas_origem} if colunas_origem else {}
            dims.extend([{"key": k + s, "label": lab, "source": origem, "kind": "tempo", "editor": ed, "order": "text", **extra}
                         for s, lab, ed in (("_ano", "Ano", True), ("_mes", "Mês", True), ("", rotulo, False))])
            falhas = sum(1 for r in linhas if not iso(r))
            if falhas:
                avisos.append(f"{rotulo}: {falhas} de {len(linhas)} linhas sem data reconhecida (coluna {origem}).")

        # Ano, Mês e Dia em colunas separadas → uma data só
        tempo_cols = [m["coluna"] for m in mapa if m["papel"] == "tempo"]
        grupos = tempo.partes(tempo_cols, linhas, idx)
        grupo_da = {c: g for g in grupos for c in g.values()}
        rotulos = {m["coluna"]: m["label"] for m in mapa}
        usadas = {m["key"] + s for m in mapa for s in ("", "_ano", "_mes")}
        for m in mapa:
            j, k, papel = idx[m["coluna"]], m["key"], m["papel"]
            if papel == "tempo" and m["coluna"] in grupo_da:
                g = grupo_da[m["coluna"]]
                if any(c["columns"] == list(g.values()) for c in compostas):
                    continue
                rot = tempo.rotulo(g, rotulos)
                base = k = chave(rot)
                n = 2
                while {k, k + "_ano", k + "_mes"} & usadas:
                    k, n = f"{base}_{n}", n + 1
                usadas |= {k, k + "_ano", k + "_mes"}
                add_tempo(k, rot, " + ".join(g.values()), tempo.montar(g, idx), list(g.values()))
                compostas.append({"key": k, "label": rot, "columns": list(g.values()), "parts": g})
            elif papel == "medida":
                cols_sql.append((k, "REAL"))
                extratores.append(lambda r, j=j: numero(r[j]) or 0.0)
                medidas.append({"key": k, "label": m["label"], "agg": "sum", "column": k, "format": "currency"})
                ruins = sum(1 for r in linhas if r[j].strip() and numero(r[j]) is None)
                if ruins:
                    avisos.append(f"{m['label']}: {ruins} valores não são números reconhecidos e entraram como zero (coluna {m['coluna']}).")
            elif papel == "tempo":
                add_tempo(k, m["label"], m["coluna"], lambda r, j=j: tempo.data_ou_periodo(r[j]))
            elif papel == "chave":
                cols_sql += [(k, "TEXT"), (k + "_tipo", "TEXT")]
                extratores.append(lambda r, j=j: mascarar(r[j]))
                extratores.append(lambda r, j=j: tipo_pessoa(r[j]))
                dims += [{"key": k, "label": m["label"] + " (mascarado)", "source": m["coluna"], "kind": "chave", "editor": False},
                         {"key": k + "_tipo", "label": "Tipo de pessoa", "source": m["coluna"], "kind": "derivada", "editor": True}]
            else:
                # grafias que só diferem em caixa/acento/espaço viram um único membro
                rep: dict[str, str] = {}
                for r in linhas:
                    v = r[j].strip() or "(não informado)"
                    c = packs.norm(v)
                    atual = rep.get(c)
                    if atual is None or (atual == atual.upper() and v != v.upper()):
                        rep[c] = v
                cols_sql.append((k, "TEXT"))
                extratores.append(lambda r, j=j, rep=rep: rep[packs.norm(r[j].strip() or "(não informado)")])
                dims.append({"key": k, "label": m["label"], "source": m["coluna"],
                             "kind": "degenerada" if papel == "degenerada" else "dimensao",
                             "editor": bool(m.get("editor")) and papel == "dimensao",
                             "group": m.get("grupo"), "part": m.get("parte")})
        # derivações do pacote de domínio
        conceito_col = {m["conceito"]: idx[m["coluna"]] for m in mapa if m.get("conceito")}
        derivador = packs.DERIVACOES.get(pack_id)
        if derivador:
            for k, lab, origem, fn, ed in derivador(presentes):
                if k in {c for c, _ in cols_sql}:
                    continue
                j = conceito_col[origem]
                cols_sql.append((k, "TEXT"))
                extratores.append(lambda r, j=j, fn=fn: fn(r[j]))
                dims.append({"key": k, "label": lab, "source": origem, "kind": "derivada", "editor": ed})
        for d in packs.obter(pack_id).get("medidas_derivadas", []):
            refs = [d.get("num"), d.get("den")] + [t for t in d.get("expr", []) if t not in "+-"]
            if all(r is None or r in presentes for r in refs):
                medidas.append({k: v for k, v in d.items()})
        medidas.append({"key": "lancamentos", "label": "Lançamentos", "agg": "count", "format": "number"})

        db = dirc / "cube.sqlite"
        tmp = dirc / "cube.sqlite.tmp"
        if tmp.exists():
            tmp.unlink()
        con = sqlite3.connect(tmp)
        try:
            con.execute("CREATE TABLE fato (" + ", ".join(f'"{c}" {t}' for c, t in cols_sql) + ")")
            ph = ",".join("?" * len(cols_sql))
            con.executemany(f"INSERT INTO fato VALUES ({ph})", ([f(r) for f in extratores] for r in linhas))
            for d in dims:
                d["cardinality"] = con.execute(f'SELECT COUNT(DISTINCT "{d["key"]}") FROM fato').fetchone()[0]
                if d["editor"] and d["cardinality"] > 400:
                    d["editor"] = False
                if d["editor"]:
                    con.execute(f'CREATE INDEX "ix_{d["key"]}" ON fato("{d["key"]}")')
            con.commit()
        finally:
            con.close()
        os.replace(tmp, db)

        editor_dims = [d["key"] for d in dims if d["editor"]]
        hier = [h | {"levels": [l for l in h["levels"] if l in {d["key"] for d in dims}]}
                for h in packs.HIERARQUIAS.get(pack_id, [])]
        man.update({
            "status": "proposta", "built_at": _agora(), "mapping": mapa,
            "dimensions": dims, "measures": medidas, "hierarchies": [h for h in hier if len(h["levels"]) > 1],
            "editor": {"dimensions": editor_dims, "scope_dimensions": editor_dims,
                       "default_measure": next(m["key"] for m in medidas if m["agg"] == "sum")},
            "time_parts": compostas, "warnings": avisos,
            "storage": {"engine": "sqlite", "file": "cube.sqlite", "table": "fato", "rows": len(linhas)},
        })
        man.pop("approved_at", None)
        _gravar_json(dirc / "manifest.json", man)
        return man


# ------------------------------------------------------------------ catálogo
def carregar(project_id: str, cube_id: str) -> dict:
    path = pasta(project_id, cube_id) / "manifest.json"
    if not path.is_file():
        raise KeyError("Cubo não encontrado")
    man = json.loads(path.read_text(encoding="utf-8"))
    if man.get("schema") != SCHEMA:
        raise ValueError("Manifesto de cubo incompatível")
    return man


def listar(project_id: str | None = None, somente_aprovados: bool = False) -> list[dict]:
    base = raiz()
    alvos = [base / _pid(project_id)] if project_id else ([p for p in base.iterdir() if p.is_dir()] if base.exists() else [])
    out = []
    for proj in alvos:
        for mf in sorted((proj / "cubes").glob("cub-*/manifest.json")):
            try:
                m = json.loads(mf.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if somente_aprovados and m.get("status") != "aprovado":
                continue
            out.append({k: m.get(k) for k in ("id", "project_id", "name", "status", "pack", "created_at", "approved_at", "teach_session")}
                       | {"rows": (m.get("source") or {}).get("rows"), "integrado": bool(m.get("integracao")),
                          "integracao": {k: (m.get("integracao") or {}).get(k) for k in ("principal", "ligado")} if m.get("integracao") else None,
                          "dimensions": len(m.get("dimensions") or []), "measures": len(m.get("measures") or [])})
    return out


def aprovar(project_id: str, cube_id: str, responsavel: str = "") -> dict:
    with LOCK:
        man = carregar(project_id, cube_id)
        if man.get("status") not in ("proposta", "aprovado"):
            raise ValueError("Construa o cubo antes de aprovar")
        man.update(status="aprovado", approved_at=_agora(), approved_by=str(responsavel)[:120])
        _gravar_json(pasta(project_id, cube_id) / "manifest.json", man)
        return man
