"""Ensinar o assunto: dados + conhecimento num só fluxo.

Etapas de uma sessão de ensino (uma tabela; uma ou mais fontes com as mesmas colunas):
  1. fontes      planilhas/CSV já recebidos (originais preservados) e documentos lidos
  2. traducao    nomes claros das colunas; siglas resolvidas pelo glossário ou perguntadas
  3. limpeza     achados (linhas sem valor, duplicadas, mesmo código com nomes diferentes...)
                 viram regras explícitas e reversíveis; o original nunca é alterado
  4. contexto    narração livre do usuário ("ata de reunião") + perguntas-guia
  5. catalogo    pacote para o Claude (prompt). Enquanto a API não está ligada o usuário
                 executa o prompt manualmente e cola a resposta; o sistema valida.
                 As perguntas que vierem na resposta são respondidas ali mesmo e geram
                 uma nova rodada (novo prompt, nova resposta), quantas vezes for preciso
  6. cubo        cubo construído a partir do catálogo aprovado + regras de limpeza

Privacidade: o prompt leva nomes, estatísticas e poucos exemplos por coluna, com CPF/CNPJ,
e-mails e telefones mascarados e nomes de pessoas omitidos. Nunca leva a planilha.
Nada é aprovado sem confirmação explícita.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import threading
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path

import bi_factory_projects as projects

LOCK = threading.RLock()
ETAPAS = ["fontes", "traducao", "limpeza", "contexto", "catalogo", "cubo"]
TIPOS = {"valor", "data", "codigo", "descricao", "documento", "nao_usar"}

# Siglas frequentes em bases públicas e administrativas. O glossário do projeto tem precedência.
SIGLAS = {
    "vl": "valor", "vlr": "valor", "val": "valor", "tot": "total", "qt": "quantidade", "qtd": "quantidade",
    "qtde": "quantidade", "nr": "número", "num": "número", "no": "número", "n": "número", "nro": "número",
    "cd": "código", "cod": "código", "id": "identificador", "dt": "data", "dta": "data", "nm": "nome",
    "ds": "descrição", "desc": "descrição", "dsc": "descrição", "emp": "empenho", "empenh": "empenho",
    "liq": "liquidação", "liquid": "liquidação", "pag": "pagamento", "pgto": "pagamento", "pgt": "pagamento",
    "ug": "unidade gestora", "uge": "unidade gestora", "uo": "unidade orçamentária",
    "orc": "orçamento", "orcam": "orçamento", "dot": "dotação", "fte": "fonte", "fr": "fonte de recurso",
    "nat": "natureza", "nd": "natureza da despesa", "elem": "elemento", "mod": "modalidade",
    "func": "função", "subfunc": "subfunção", "prog": "programa", "proj": "projeto", "ativ": "atividade",
    "cred": "credor", "forn": "fornecedor", "benef": "beneficiário", "serv": "servidor", "mat": "matrícula",
    "sal": "salário", "rem": "remuneração", "desc_": "desconto", "contr": "contrato", "proc": "processo",
    "exerc": "exercício", "ano": "ano", "mes": "mês", "dia": "dia", "uf": "UF", "mun": "município",
    "cpf": "CPF", "cnpj": "CNPJ", "rp": "restos a pagar", "rap": "restos a pagar", "ne": "nota de empenho",
    "nl": "nota de liquidação", "ob": "ordem bancária", "op": "ordem de pagamento", "sit": "situação",
    "tp": "tipo", "tip": "tipo", "cat": "categoria", "grp": "grupo", "gr": "grupo", "sec": "secretaria",
    "orgao": "órgão", "org": "órgão", "ent": "entidade", "unid": "unidade", "obs": "observação",
    "perc": "percentual", "pct": "percentual", "aliq": "alíquota", "acum": "acumulado", "atu": "atualizado",
    "ini": "inicial", "fin": "final", "ref": "referência", "comp": "competência", "seq": "sequencial",
}
# Palavras curtas que não são siglas a perguntar.
PALAVRAS = {"nome", "data", "tipo", "ano", "mes", "dia", "hora", "item", "lote", "ativo", "saldo", "total", "valor",
            "fonte", "grupo", "orgao", "meta", "obra", "taxa", "cota", "nota", "base", "conta", "renda", "custo",
            "sexo", "idade", "cargo", "setor", "local", "bairro", "cidade", "status", "fase", "etapa", "ordem", "plano",
            "mestre", "pago", "pagos", "liquido", "bruto", "parcela", "processo", "contrato", "empenho", "unidade", "gestora"}
COMUNS = {"de", "do", "da", "dos", "das", "e", "o", "a", "os", "as", "em", "no", "na", "por", "para", "com",
          "sem", "ano", "mes", "dia", "uf", "id", "cpf", "cnpj", "cep", "ip", "pis", "rg", "sus", "fgts",
          "inss", "irrf", "icms", "iss", "ipva", "iptu", "rreo", "rgf", "loa", "ldo", "ppa", "siafi"}
PESSOA = re.compile(r"credor|favorecid|servidor|benefici|fornecedor|pessoa|nome do|contribuinte|paciente|aluno|cidad", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
FONE = re.compile(r"\(?\d{2}\)?\s?9?\d{4}-?\d{4}")
CPF = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}")
CNPJ = re.compile(r"\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}")


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(s).lower()) if not unicodedata.combining(c)).strip()


def _pasta(pid: str) -> Path:
    projects.get(pid)
    p = projects.DIR / pid / "ensino"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _ler(path: Path, padrao):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _gravar(path: Path, dados) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _sid(sid: str) -> str:
    if not isinstance(sid, str) or not re.fullmatch(r"ens-[0-9a-f]{12}", sid):
        raise ValueError("Sessão de ensino inválida")
    return sid


def carregar(pid: str, sid: str) -> dict:
    s = _ler(_pasta(pid) / f"{_sid(sid)}.json", None)
    if s is None:
        raise KeyError("Sessão de ensino não encontrada")
    return s


def _salvar(pid: str, s: dict) -> dict:
    s["atualizado_em"] = _agora()
    _gravar(_pasta(pid) / f"{s['id']}.json", s)
    return s


def listar(pid: str) -> list[dict]:
    out = []
    for f in sorted(_pasta(pid).glob("ens-*.json")):
        s = _ler(f, None)
        if s:
            out.append({k: s.get(k) for k in ("id", "nome", "etapa", "linhas", "criado_em", "atualizado_em")}
                       | {"fontes": [o["file"] for o in s.get("origem", []) if o.get("ativa", True)], "dados_em": (s.get("cargas") or [{"em": s.get("criado_em")}])[-1]["em"], "catalogo": (s.get("catalogo") or {}).get("status"),
                          "cubo": (s.get("cubo") or {}).get("id")})
    return out


def glossario(pid: str) -> dict:
    return _ler(_pasta(pid) / "glossario.json", {})


def memoria(pid: str) -> dict:
    """Catálogo aprendido do projeto: coluna normalizada -> entendimento aprovado."""
    return _ler(_pasta(pid) / "catalogo.json", {"campos": {}, "contextos": []})


# ---------------------------------------------------------------- leitura das fontes
def _tabela(pid: str, ids: list[str]):
    import bi_cube_api as api
    import bi_factory_analytics_adapter as analytics
    import bi_knowledge_domains as dom
    import hashlib
    if not isinstance(ids, list) or not 1 <= len(ids) <= 20:
        raise ValueError("Escolha de 1 a 20 fontes")
    ids = list(dict.fromkeys(analytics._validated_id(a) for a in ids))
    reg = dom.load(pid)
    fontes = [dom.source_for(reg, a) for a in ids]
    cab0, linhas, origem = None, [], []
    for aid, f in zip(ids, fontes):
        raw = api._original(analytics, f, aid).read_bytes()
        cab, ls, aba = api._como_csv(f["name"], raw, None)
        if cab0 is None:
            cab0 = cab
        elif [api._norm_col(c) for c in cab] != [api._norm_col(c) for c in cab0]:
            raise ValueError(f"{f['name']} tem colunas diferentes de {fontes[0]['name']}; ensine uma tabela por vez")
        linhas += ls
        origem.append({"analysis_id": aid, "file": f["name"], "sheet": aba, "rows": len(ls),
                       "sha256": hashlib.sha256(raw).hexdigest(), "domain_id": f["domain_id"]})
    assunto = next((d.get("subject") or d.get("name") for d in reg.get("domains", []) if d["id"] == fontes[0]["domain_id"]), "")
    return cab0, linhas, origem, assunto


# ---------------------------------------------------------------- 2. tradução
def _tokens(nome: str) -> list[str]:
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(nome))
    return [t for t in re.split(r"[^0-9A-Za-zÀ-ÿº°]+", s) if t]


def _sigla_suspeita(t: str) -> bool:
    n = _norm(t)
    if n in COMUNS or n.isdigit() or len(n) < 2:
        return False
    if n in SIGLAS:
        return False
    if n in PALAVRAS:
        return False
    vogais = sum(c in "aeiou" for c in n)
    # 'Nome', 'Data' (palavras com inicial maiúscula) não são siglas; 'EMP', 'TOT', 'vlr', 'xpto' são
    return vogais == 0 or (t.isupper() and len(n) <= 4) or len(n) <= 3 or (t.islower() and len(n) <= 4)


def traduzir_nome(nome: str, gloss: dict) -> tuple[str, list[str]]:
    """Nome claro proposto e siglas que precisam ser explicadas pelo usuário."""
    partes, duvidas = [], []
    for t in _tokens(nome):
        n = _norm(t)
        if n in gloss:
            partes.append(gloss[n])
        elif n in SIGLAS:
            partes.append(SIGLAS[n])
        else:
            if _sigla_suspeita(t):
                duvidas.append(t.upper())
            partes.append(t if t.isupper() and len(t) <= 4 and n not in PALAVRAS else t.lower())
    claro = " ".join(partes).strip()
    claro = claro[:1].upper() + claro[1:]
    return claro, list(dict.fromkeys(duvidas))


# ---------------------------------------------------------------- 3. limpeza
def _vazio(v: str) -> bool:
    return not str(v).strip()


def _zero_ou_vazio(v: str) -> bool:
    from core.cube.profile import numero
    if _vazio(v):
        return True
    x = numero(v)
    return x is not None and abs(x) < 1e-9


def achados(cab: list[str], linhas: list[list[str]], perf: list[dict], claros: list[str] | None = None) -> list[dict]:
    """Achados de qualidade. `claros` são os nomes já traduzidos (CD_UG -> Código unidade gestora)."""
    from core.cube.profile import grupo_de
    n = len(linhas)
    claros = claros or cab
    ident = re.compile(r"^(n|no|nr|num|numero|cd|cod|codigo|id|identificador|ano|mes|exercicio|sequencial|contrato|processo|matricula|cpf|cnpj)\b")
    valor_nome = re.compile(r"valor|vl\b|total|saldo|quant|qtd|montante|empenhad|liquidad|pago\b|pagament|receita|despesa|salari|remunera|custo|preco|import")
    def eh_valor(j: int, p: dict) -> bool:
        nome = _norm(claros[j]) + " " + _norm(" ".join(_tokens(p["coluna"])))
        if p["numerico_pct"] < 95 or p["distintos"] <= 20 or ident.match(nome):
            return False
        if any(re.match(r"^0\d", str(a)) for a in p["amostras"]):   # 074209: zeros à esquerda = identificador
            return False
        return bool(valor_nome.search(nome)) or p["decimal_pct"] >= 5
    valores = [j for j, p in enumerate(perf) if eh_valor(j, p)]
    datas = [j for j, p in enumerate(perf) if p["data_pct"] >= 80]
    out = []
    if valores:
        sem_valor = [i for i, r in enumerate(linhas) if all(_zero_ou_vazio(r[j]) for j in valores)]
        if sem_valor:
            sem_data = sum(1 for i in sem_valor if datas and all(_vazio(linhas[i][j]) for j in datas))
            out.append({
                "id": "linhas_sem_valor", "linhas": len(sem_valor),
                "titulo": f"{len(sem_valor):,} linhas com valor zero ou em branco".replace(",", "."),
                "detalhe": ("Em " + " e ".join(cab[j] for j in valores) + " todas estão zeradas ou vazias"
                            + (f"; {sem_data:,} delas também sem data".replace(",", ".") if sem_data else "")
                            + ". Costumam ser registros sem movimento. Somas não mudam; a contagem de lançamentos muda."),
                "colunas": [cab[j] for j in valores], "opcoes": ["manter", "excluir"], "padrao": "manter"})
    for j in valores:
        neg = perf[j].get("negativos", 0)
        if neg:
            out.append({"id": f"negativos:{cab[j]}", "linhas": neg,
                        "titulo": f"{neg:,} linhas com {cab[j]} negativo".replace(",", "."),
                        "detalhe": "Valores negativos costumam ser anulações ou estornos. Eles entram na soma e reduzem o total; não é preciso excluir.",
                        "colunas": [cab[j]], "opcoes": ["manter"], "padrao": "manter", "informativo": True})
    vistos, dup, dup_sem_valor = set(), 0, 0
    for r in linhas:
        t = tuple(r)
        if t in vistos:
            dup += 1
            if valores and all(_zero_ou_vazio(r[j]) for j in valores):
                dup_sem_valor += 1
        else:
            vistos.add(t)
    if dup:
        out.append({"id": "linhas_duplicadas", "linhas": dup,
                    "titulo": f"{dup:,} linhas repetidas (idênticas a outra)".replace(",", "."),
                    "detalhe": "Linhas com todos os campos iguais"
                    + (f" ({dup_sem_valor:,} delas são linhas sem valor)".replace(",", ".") if dup_sem_valor else "")
                    + ". Podem ser lançamentos legítimos (ex.: itens diferentes com o mesmo valor) ou erro de exportação. Na dúvida, mantenha.",
                    "opcoes": ["manter", "excluir"], "padrao": "manter"})
    # código com mais de um nome (ex.: Código/Nome Unidade Gestora)
    grupos = collections.defaultdict(dict)
    for j, c in enumerate(claros):
        g, parte = grupo_de(c)
        if parte:
            grupos[_norm(g)][parte] = j
    for g, partes in grupos.items():
        if "codigo" in partes and "descricao" in partes:
            jc, jd = partes["codigo"], partes["descricao"]
            nomes = collections.defaultdict(collections.Counter)
            for r in linhas:
                if r[jc].strip():
                    nomes[r[jc].strip()][r[jd].strip()] += 1
            varios = {k: v for k, v in nomes.items() if len(v) > 1}
            if varios:
                ex = next(iter(varios.items()))
                out.append({"id": f"codigo_varios_nomes:{cab[jc]}|{cab[jd]}", "linhas": sum(sum(v.values()) for v in varios.values()),
                            "titulo": f"{len(varios)} código(s) de {cab[jc]} aparecem com mais de um nome",
                            "detalhe": f"Ex.: {ex[0]} → " + " | ".join(list(ex[1])[:3])
                            + ". Pode ser mudança de nome ao longo do tempo. Padronizar usa o nome mais frequente de cada código.",
                            "colunas": [cab[jc], cab[jd]], "opcoes": ["manter", "padronizar"], "padrao": "padronizar"})
    for j, p in enumerate(perf):
        if p["nulos_pct"] >= 20:
            out.append({"id": f"coluna_vazia:{cab[j]}", "linhas": round(n * p["nulos_pct"] / 100),
                        "titulo": f"{cab[j]}: {p['nulos_pct']:.1f}% em branco".replace(".", ","),
                        "detalhe": "No cubo os brancos aparecem como “(não informado)”." + (" Coluna totalmente vazia: pode ser ignorada." if p["nulos_pct"] >= 99.9 else ""),
                        "colunas": [cab[j]], "opcoes": ["manter"], "padrao": "manter", "informativo": True})
    variantes = []
    for j, p in enumerate(perf):
        if p["numerico_pct"] < 50 and p["distintos"] <= 5000:
            vistos = collections.defaultdict(set)
            for r in linhas:
                v = r[j].strip()
                if v:
                    vistos[re.sub(r"\s+", " ", _norm(v))].add(v)
            k = sum(1 for s in vistos.values() if len(s) > 1)
            if k:
                variantes.append(f"{cab[j]} ({k})")
    if variantes:
        out.append({"id": "grafias", "titulo": "Grafias diferentes do mesmo valor (maiúsculas, acentos, espaços)",
                    "detalhe": "Unificadas automaticamente no cubo: " + ", ".join(variantes) + ".",
                    "opcoes": ["manter"], "padrao": "manter", "informativo": True})
    return out


def aplicar_regras(cab: list[str], linhas: list[list[str]], regras: dict) -> tuple[list[list[str]], list[str]]:
    """Aplica as decisões de limpeza sobre uma cópia das linhas (o original fica intacto)."""
    feito = []
    idx = {c: j for j, c in enumerate(cab)}
    for rid, acao in (regras or {}).items():
        if rid == "linhas_sem_valor" and acao.get("acao") == "excluir":
            cols = [idx[c] for c in acao.get("colunas", []) if c in idx]
            if cols:
                antes = len(linhas)
                linhas = [r for r in linhas if not all(_zero_ou_vazio(r[j]) for j in cols)]
                feito.append(f"{antes - len(linhas):,} linhas sem valor excluídas".replace(",", "."))
        elif rid == "linhas_duplicadas" and acao.get("acao") == "excluir":
            vistos, novas = set(), []
            for r in linhas:
                t = tuple(r)
                if t not in vistos:
                    vistos.add(t)
                    novas.append(r)
            feito.append(f"{len(linhas) - len(novas):,} linhas duplicadas excluídas".replace(",", "."))
            linhas = novas
        elif rid.startswith("codigo_varios_nomes:") and acao.get("acao") == "padronizar":
            cc, cd = rid.split(":", 1)[1].split("|", 1)
            if cc in idx and cd in idx:
                jc, jd = idx[cc], idx[cd]
                cont = collections.defaultdict(collections.Counter)
                for r in linhas:
                    cont[r[jc].strip()][r[jd].strip()] += 1
                melhor = {k: v.most_common(1)[0][0] for k, v in cont.items()}
                linhas = [r[:jd] + [melhor.get(r[jc].strip(), r[jd])] + r[jd + 1:] for r in linhas]
                feito.append(f"{cd} padronizado pelo nome mais frequente de cada {cc}")
    return linhas, feito


# ---------------------------------------------------------------- sessão
def _mascarar(v: str) -> str:
    v = CNPJ.sub("**.***.***/****-**", str(v))
    v = CPF.sub("***.***.***-**", v)
    v = EMAIL.sub("[e-mail]", v)
    return FONE.sub("[telefone]", v)


def _exemplos(p: dict) -> list[str]:
    if PESSOA.search(p["coluna"]) and p["distintos"] > 30:
        return ["[nome de pessoa omitido]"]
    return [_mascarar(str(a))[:60] for a in p["amostras"][:4]]


def _perfilar(cab: list[str], linhas: list[list[str]]) -> list[dict]:
    from core.cube.profile import numero, perfil
    perf = perfil(cab, linhas)
    for j, p in enumerate(perf):
        if p["numerico_pct"] >= 95:
            p["negativos"] = sum(1 for r in linhas if (x := numero(r[j])) is not None and x < 0)
    return perf


def _estatisticas(p: dict) -> dict:
    return {"distintos": p["distintos"], "vazios_pct": p["nulos_pct"], "numerico_pct": p["numerico_pct"],
            "data_pct": p["data_pct"], "negativos": p.get("negativos", 0), "exemplos": _exemplos(p)}


def reanalisar(pid: str, s: dict, cab: list[str], linhas: list[list[str]]) -> list[str]:
    """Dados novos no mesmo assunto: atualiza estatísticas e achados, mantendo nomes e decisões do usuário.
    Devolve os achados que pedem decisão e não existiam antes."""
    ordem = _perfilar(cab, linhas)
    perf = {p["coluna"]: p for p in ordem}
    for c in s["colunas"]:
        c.update(_estatisticas(perf[c["coluna"]]))
    antes = {a["id"]: a for a in s["achados"]}
    s["achados"] = achados(cab, linhas, ordem, [c["nome_claro"] for c in s["colunas"]])
    for a in s["achados"]:
        if a["id"] in antes:
            if "decisao" in antes[a["id"]]:
                a["decisao"] = antes[a["id"]]["decisao"]
        else:
            a["decisao"] = "manter"  # nada novo é aplicado sem o usuário decidir
    return [a["titulo"] for a in s["achados"] if a["id"] not in antes and not a.get("informativo")]


def criar(pid: str, body: dict) -> dict:
    cab, linhas, origem, assunto = _tabela(pid, body.get("analysis_ids") or [])
    perf = _perfilar(cab, linhas)
    gloss = glossario(pid)
    mem = memoria(pid)["campos"]
    colunas = []
    for p in perf:
        claro, duvidas = traduzir_nome(p["coluna"], gloss)
        lembrado = mem.get(_norm(p["coluna"]))
        colunas.append({
            "coluna": p["coluna"], "nome_claro": (lembrado or {}).get("nome_claro") or claro, "siglas": duvidas,
            **_estatisticas(p), "aprendido": bool(lembrado)})
    s = {"id": "ens-" + uuid.uuid4().hex[:12], "nome": str(body.get("nome") or "").strip()[:120]
         or (assunto + " — " + (origem[0]["file"] if len(origem) == 1 else f"{len(origem)} fontes")).strip(" —"),
         "assunto": assunto, "origem": origem, "linhas": len(linhas), "colunas": colunas,
         "achados": achados(cab, linhas, perf, [c["nome_claro"] for c in colunas]), "regras": {}, "contexto": {}, "etapa": "traducao",
         "criado_em": _agora()}
    with LOCK:
        return _salvar(pid, s)


def salvar_traducao(pid: str, sid: str, body: dict) -> dict:
    with LOCK:
        s = carregar(pid, sid)
        gloss = glossario(pid)
        novos = body.get("glossario") or {}
        if not isinstance(novos, dict):
            raise ValueError("Glossário inválido")
        for sigla, sig in novos.items():
            sig = str(sig or "").strip()
            if sig:
                gloss[_norm(sigla)[:20]] = sig[:80]
        _gravar(_pasta(pid) / "glossario.json", gloss)
        nomes = body.get("nomes") or {}
        for c in s["colunas"]:
            if c["coluna"] in nomes and str(nomes[c["coluna"]]).strip():
                c["nome_claro"] = str(nomes[c["coluna"]]).strip()[:120]
                c["editado"] = True
            elif not c.get("editado") and not c.get("aprendido"):
                c["nome_claro"], _ = traduzir_nome(c["coluna"], gloss)
            c["siglas"] = [t for t in c["siglas"] if _norm(t) not in gloss]
        s["etapa"] = "limpeza"
        return _salvar(pid, s)


def salvar_limpeza(pid: str, sid: str, body: dict) -> dict:
    with LOCK:
        s = carregar(pid, sid)
        dec = body.get("decisoes") or {}
        regras = {}
        for a in s["achados"]:
            acao = dec.get(a["id"], a.get("padrao", "manter"))
            if acao not in a.get("opcoes", ["manter"]):
                raise ValueError(f"Opção inválida para {a['titulo']}")
            a["decisao"] = acao
            if acao != "manter":
                regras[a["id"]] = {"acao": acao, "colunas": a.get("colunas", [])}
        s["regras"] = regras
        s["etapa"] = "contexto"
        return _salvar(pid, s)


PERGUNTAS = [
    ("origem", "De onde vem esta tabela e de que período?"),
    ("grao", "O que cada linha representa? (um empenho, um pagamento, um servidor por mês...)"),
    ("valores", "Quais valores importam e como se relacionam entre si?"),
    ("objetivo", "O que você quer enxergar nos painéis?"),
]


def salvar_contexto(pid: str, sid: str, body: dict) -> dict:
    with LOCK:
        s = carregar(pid, sid)
        ctx = {k: str(body.get(k) or "").strip()[:4000] for k, _ in PERGUNTAS}
        ctx["narrativa"] = str(body.get("narrativa") or "").strip()[:20000]
        ctx["documentos"] = [str(d) for d in (body.get("documentos") or [])][:30]
        s["contexto"] = ctx
        s["etapa"] = "catalogo"
        return _salvar(pid, s)


# ---------------------------------------------------------------- rodadas de perguntas e respostas
def _pergunta(x) -> str:
    """Texto da pergunta; a resposta do Claude pode trazê-la como texto ou como objeto."""
    if isinstance(x, dict):
        x = x.get("pergunta") or x.get("texto") or x.get("duvida") or json.dumps(x, ensure_ascii=False)
    return re.sub(r"\s+", " ", str(x or "")).strip()[:1000]


def _rodada_em_curso(s: dict) -> dict | None:
    """Última rodada ainda não incorporada a um catálogo (guardada ou aguardando o Claude)."""
    r = (s.get("rodadas") or [None])[-1]
    return r if r and r["status"] != "incorporada" else None


def _guardar_respostas(s: dict, body: dict, status: str | None = None) -> dict | None:
    """Grava as respostas da rodada em curso (substitui o que já estava nela)."""
    dadas = body.get("respostas") or []
    if not isinstance(dadas, list):
        raise ValueError("Respostas inválidas")
    texto = {_norm(_pergunta(x.get("pergunta"))): str(x.get("resposta") or "").strip()[:4000] for x in dadas if isinstance(x, dict)}
    perguntas = [q for q in map(_pergunta, (s.get("catalogo") or {}).get("perguntas") or []) if q]
    respostas = [{"pergunta": q, "resposta": texto.get(_norm(q), "")} for q in perguntas]
    complemento = str(body.get("complemento") or "").strip()[:20000]
    atual = _rodada_em_curso(s)
    if not complemento and not any(x["resposta"] for x in respostas):
        if atual:  # o usuário apagou tudo
            s["rodadas"].remove(atual)
        return None
    if atual is None:
        atual = {"n": len(s.get("rodadas") or []) + 1, "status": "guardada"}
        s.setdefault("rodadas", []).append(atual)
    atual.update(respostas=respostas, complemento=complemento, respondido_em=_agora())
    if status:
        atual["status"] = status
    return atual


def salvar_respostas(pid: str, sid: str, body: dict) -> dict:
    """Rascunho: guarda o que já foi digitado, sem gerar nova rodada."""
    with LOCK:
        s = carregar(pid, sid)
        if not s.get("catalogo"):
            raise ValueError("Ainda não há catálogo recebido")
        _guardar_respostas(s, body)
        return _salvar(pid, s)


def complementar(pid: str, sid: str, body: dict) -> dict:
    """Respostas às perguntas do Claude + texto livre -> novo prompt para a próxima rodada."""
    with LOCK:
        s = carregar(pid, sid)
        cat = s.get("catalogo")
        if not cat:
            raise ValueError("Ainda não há catálogo recebido")
        if _guardar_respostas(s, body, "aguardando") is None:
            raise ValueError("Responda ao menos uma pergunta ou escreva um complemento")
        _ajustar(cat, body.get("campos"))
        _salvar(pid, s)
    return {"sessao": s, "prompt": montar_prompt(pid, sid)}


def _secao_rodadas(s: dict) -> list[str]:
    """Catálogo atual e tudo o que o usuário já respondeu, para o Claude completar."""
    rodadas, cat = s.get("rodadas") or [], s.get("catalogo")
    if not rodadas:
        return []
    out = []
    if cat:
        atual = {k: cat.get(k) for k in ("assunto", "resumo", "grao")}
        atual["campos"] = [{k: c.get(k) for k in ("coluna", "nome_claro", "conceito", "definicao", "tipo", "dimensao", "evidencia", "confianca")} for c in cat["campos"]]
        atual |= {k: cat.get(k) or [] for k in ("medidas_sugeridas", "hierarquias", "regras_de_negocio")}
        out += ["", "## Catálogo atual (resposta da rodada anterior)", "```json", json.dumps(atual, ensure_ascii=False, indent=1), "```"]
        fixos = [f"- {c['coluna']}: " + ", ".join(f"{k} = {c[k] or '(vazio)'}" for k in c["corrigido"]) for c in cat["campos"] if c.get("corrigido")]
        if fixos:
            out += ["", "## Correções feitas pelo usuário no catálogo (mantenha)"] + fixos
    out += ["", "## Respostas do usuário às perguntas (valem mais que qualquer suposição anterior)"]
    respondidas = {_norm(x["pergunta"]) for r in rodadas for x in r["respostas"] if x["resposta"]}
    abertas = {}
    for r in rodadas:
        out.append(f"### Rodada {r['n']}")
        for x in r["respostas"]:
            if x["resposta"]:
                out += [f"- Pergunta: {x['pergunta']}", f"  Resposta: {x['resposta']}"]
            elif _norm(x["pergunta"]) not in respondidas:
                abertas[_norm(x["pergunta"])] = x["pergunta"]
        if r["complemento"]:
            out += ["Complemento do usuário:", r["complemento"]]
    if abertas:
        out += ["", "## Perguntas que o usuário preferiu não responder (não repita; siga a hipótese mais segura e diga isso)"]
        out += [f"- {q}" for q in abertas.values()]
    out += ["", "## O que fazer nesta rodada",
            "Atualize o catálogo atual com as respostas acima e devolva o JSON COMPLETO, não só o que mudou.",
            "- Incorpore cada resposta em definições, grão, medidas e regras de negócio; retire as hipóteses que ela resolveu e reveja a confiança.",
            "- Em \"evidencia\", cite 'resposta do usuário' quando for o caso. Se uma resposta contradisser os dados, diga isso.",
            "- Em \"perguntas\", traga só dúvidas NOVAS que mudem o cubo. Se não houver, devolva [] para o usuário gerar o cubo."]
    return out


# ---------------------------------------------------------------- 5. pacote/prompt para o Claude
def _trechos(pid: str, s: dict, docs: list[str]) -> dict:
    """Até 2 trechos por coluna: primeiro os que DEFINEM o termo; no máximo um trecho
    que só o menciona. A mesma página não se repete entre colunas."""
    import bi_domain_field_semantics as fs
    out, usados = {}, set()
    for c in s["colunas"]:
        hits = []
        for nome in dict.fromkeys([c["nome_claro"], c["coluna"]]):
            try:
                hits += fs.document_hits(pid, {"original_name": nome, "sheet": "", "technical_name": nome}, limit=5)
            except Exception:  # noqa: BLE001 - trechos são opcionais
                pass
        hits.sort(key=lambda h: (not h.get("suggestion"), not h.get("whole_term", True)))
        sel, mencoes = [], 0
        for h in hits:
            k = (h["document_id"], h["page"])
            if (docs and h["document_id"] not in docs) or k in usados:
                continue
            if not h.get("suggestion"):
                if mencoes or not h.get("whole_term", True):
                    continue
                mencoes += 1
            usados.add(k)
            sel.append({"doc": h.get("title"), "pagina": h["page"], "define": bool(h.get("suggestion")),
                        "texto": re.sub(r"\s+", " ", h.get("suggestion") or h["excerpt"])[:300 if not h.get("suggestion") else 450]})
            if len(sel) == 2:
                break
        if sel:
            out[c["coluna"]] = sel
    return out


ESQUEMA = """{
  "assunto": "nome curto do assunto",
  "resumo": "2 a 4 frases: o que é esta tabela no contexto do negócio",
  "grao": "o que cada linha representa",
  "campos": [
    {
      "coluna": "nome EXATO da coluna, como na lista",
      "nome_claro": "nome em linguagem natural",
      "conceito": "conceito de negócio (ex.: Empenho, Unidade gestora, Valor empenhado)",
      "definicao": "definição curta no contexto, citando a norma quando houver",
      "tipo": "valor | data | codigo | descricao | documento | nao_usar",
      "dimensao": "nome da dimensão a que o campo pertence (obrigatório para codigo/descricao/documento; vazio para valor/data/nao_usar)",
      "evidencia": "de onde veio o entendimento: 'narração', 'MDF p. 191', 'exemplos', 'nome do campo'",
      "confianca": 0
    }
  ],
  "medidas_sugeridas": [{"nome": "...", "formula": "em termos das colunas (ex.: Empenhado - Liquidado)", "por_que": "..."}],
  "hierarquias": [{"nome": "...", "niveis": ["dimensão mais alta", "...", "mais detalhada"]}],
  "regras_de_negocio": ["regras que o painel precisa respeitar (ex.: não somar saldos acumulados)"],
  "perguntas": ["dúvidas que só o usuário pode responder"]
}"""


def montar_prompt(pid: str, sid: str) -> dict:
    s = carregar(pid, sid)
    ctx = s.get("contexto") or {}
    trechos = _trechos(pid, s, ctx.get("documentos") or [])
    gloss = glossario(pid)
    mem = memoria(pid)
    linhas = ["Você é analista de dados e de negócio. Vai catalogar os campos de uma tabela para montar um cubo de BI.",
              "Use o CONTEXTO narrado pelo usuário e os TRECHOS DOS DOCUMENTOS como base. Quando não houver evidência, diga isso e baixe a confiança.",
              "", "## Tarefa",
              "Para CADA coluna da tabela, identifique o conceito de negócio, escreva uma definição curta e classifique o tipo:",
              "- valor: número que faz sentido SOMAR (valores monetários, quantidades)",
              "- data: data do fato; vira a dimensão Tempo (ano, mês, data). Se ano, mês e dia vierem em colunas separadas, classifique cada uma como data: o sistema junta as três numa data só",
              "- codigo: código/número que identifica algo (é o código de uma dimensão)",
              "- descricao: nome/descrição de algo (é a descrição de uma dimensão)",
              "- documento: CPF ou CNPJ",
              "- nao_usar: campo sem utilidade analítica",
              "Código e descrição da MESMA coisa devem ter o MESMO nome de dimensão (ex.: código e nome da unidade gestora → dimensão 'Unidade gestora').",
              "Números que identificam (número do empenho, ano, código) NÃO são valor.",
              "",
              f"## Tabela: {s['nome']}",
              f"Linhas: {s['linhas']:,}".replace(",", "."), f"Arquivos: {', '.join(o['file'] for o in s['origem'] if o.get('ativa', True))}", ""]
    linhas.append("| coluna | nome claro | valores diferentes | % em branco | % numérico | % data | linhas negativas | exemplos |")
    linhas.append("|---|---|---|---|---|---|---|---|")
    for c in s["colunas"]:
        linhas.append(f"| {c['coluna']} | {c['nome_claro']} | {c['distintos']} | {c['vazios_pct']} | {c['numerico_pct']} | {c['data_pct']} | {c.get('negativos', 0)} | {' · '.join(c['exemplos'])} |")
    info = [a["titulo"] for a in s["achados"] if a.get("informativo")]
    if info:
        linhas += ["", "## Observações dos dados"] + [f"- {x}" for x in info]
    if gloss:
        linhas += ["", "## Glossário de siglas do projeto"] + [f"- {k.upper()} = {v}" for k, v in sorted(gloss.items())]
    decididos = [a for a in s["achados"] if a.get("decisao") and a["decisao"] != "manter"]
    if decididos:
        linhas += ["", "## Limpeza decidida pelo usuário"] + [f"- {a['titulo']}: {a['decisao']}" for a in decididos]
    linhas += ["", "## Contexto narrado pelo usuário"]
    for k, perg in PERGUNTAS:
        if ctx.get(k):
            linhas.append(f"**{perg}** {ctx[k]}")
    if ctx.get("narrativa"):
        linhas += ["", ctx["narrativa"]]
    if not any(ctx.get(k) for k, _ in PERGUNTAS) and not ctx.get("narrativa"):
        linhas.append("(o usuário não narrou o contexto; deduza com cautela e faça perguntas)")
    if trechos:
        linhas += ["", "## Trechos dos documentos do projeto (busca pelos nomes das colunas)"]
        for col, ts in trechos.items():
            for t in ts:
                linhas.append(f"- [{col}] {t['doc']}, p. {t['pagina']}{' (definição)' if t['define'] else ' (menção)'}: \"{t['texto']}\"")
    aprendidos = [f"- {v.get('nome_claro')} ({v.get('tipo')}{', dimensão ' + v['dimensao'] if v.get('dimensao') else ''}): {v.get('definicao', '')}"
                  for v in mem.get("campos", {}).values()][:60]
    if aprendidos:
        linhas += ["", "## Entendimentos já aprovados neste projeto (mantenha coerência)"] + aprendidos
    linhas += _secao_rodadas(s)
    linhas += ["", "## Formato da resposta",
               "Responda SOMENTE com um JSON válido, sem texto antes ou depois, neste formato:", "```json", ESQUEMA, "```",
               "Inclua TODAS as colunas da tabela em \"campos\", com o nome exatamente igual."]
    texto = "\n".join(linhas)
    return {"prompt": texto, "caracteres": len(texto), "colunas": len(s["colunas"]),
            "trechos": sum(len(v) for v in trechos.values()), "rodada": len(s.get("rodadas") or []) + 1}


# ---------------------------------------------------------------- resposta do Claude
def _extrair_json(texto: str) -> dict:
    t = str(texto or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if m:
        t = m.group(1)
    else:
        a, b = t.find("{"), t.rfind("}")
        if a < 0 or b <= a:
            raise ValueError("Não encontrei um JSON na resposta. Cole a resposta completa do Claude.")
        t = t[a:b + 1]
    try:
        d = json.loads(t)
    except ValueError as e:
        raise ValueError(f"O JSON da resposta está inválido: {e}") from e
    if not isinstance(d, dict):
        raise ValueError("A resposta deve ser um objeto JSON")
    return d


def receber_resposta(pid: str, sid: str, body: dict) -> dict:
    texto = body.get("texto")
    if not isinstance(texto, str) or len(texto) > 400_000:
        raise ValueError("Resposta vazia ou grande demais")
    d = _extrair_json(texto)
    marca = hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    with LOCK:
        s = carregar(pid, sid)
        antes = s.get("catalogo") or {}
        em_curso = _rodada_em_curso(s)
        aguardando = em_curso if em_curso and em_curso["status"] == "aguardando" else None
        if aguardando and antes.get("marca") == marca:
            raise ValueError("Esta é a mesma resposta da rodada anterior. Copie a resposta que o Claude deu ao novo pacote.")
        por_norm = {_norm(c["coluna"]): c["coluna"] for c in s["colunas"]}
        campos, avisos, vistos = [], [], set()
        for f in d.get("campos") or []:
            if not isinstance(f, dict):
                continue
            col = por_norm.get(_norm(f.get("coluna", "")))
            if not col:
                avisos.append(f"Coluna desconhecida na resposta: {f.get('coluna')!r} (ignorada)")
                continue
            if col in vistos:
                avisos.append(f"Coluna repetida na resposta: {col}")
                continue
            vistos.add(col)
            tipo = _norm(f.get("tipo", "")).replace(" ", "_").replace("nao_usar", "nao_usar")
            if tipo not in TIPOS:
                avisos.append(f"{col}: tipo {f.get('tipo')!r} inválido; marcado como descrição para você revisar")
                tipo = "descricao"
            dim = str(f.get("dimensao") or "").strip()[:80]
            if tipo in ("codigo", "descricao", "documento") and not dim:
                dim = next((c["nome_claro"] for c in s["colunas"] if c["coluna"] == col), col)
            try:
                conf = max(0, min(100, int(float(f.get("confianca", 0)) * (100 if 0 < float(f.get("confianca", 0)) <= 1 else 1))))
            except (TypeError, ValueError):
                conf = 0
            campos.append({"coluna": col, "nome_claro": str(f.get("nome_claro") or col)[:120],
                           "conceito": str(f.get("conceito") or "")[:120], "definicao": str(f.get("definicao") or "")[:600],
                           "tipo": tipo, "dimensao": dim if tipo in ("codigo", "descricao", "documento") else "",
                           "evidencia": str(f.get("evidencia") or "")[:200], "confianca": conf})
        faltando = [c["coluna"] for c in s["colunas"] if c["coluna"] not in vistos]
        if faltando:
            avisos.append("Colunas sem resposta (revise): " + ", ".join(faltando))
            for c in s["colunas"]:
                if c["coluna"] in faltando:
                    campos.append({"coluna": c["coluna"], "nome_claro": c["nome_claro"], "conceito": "", "definicao": "",
                                   "tipo": "nao_usar", "dimensao": "", "evidencia": "sem resposta", "confianca": 0})
        # o que o usuário corrigiu à mão não é desfeito por uma nova resposta
        fixos = {c["coluna"]: c for c in antes.get("campos") or [] if c.get("corrigido")}
        for c in campos:
            f = fixos.get(c["coluna"])
            if f:
                if any(_norm(c[k]) != _norm(f[k]) for k in f["corrigido"]):
                    avisos.append(f"{c['coluna']}: mantida a sua correção; o Claude propôs {c['tipo']}"
                                  + (f", dimensão {c['dimensao']}" if c["dimensao"] else "") + f", nome {c['nome_claro']}")
                c.update({k: f[k] for k in f["corrigido"]}, corrigido=f["corrigido"])
                if c["tipo"] not in ("codigo", "descricao", "documento"):
                    c["dimensao"] = ""
                elif not c["dimensao"]:
                    c["dimensao"] = c["nome_claro"]
        if not any(c["tipo"] == "valor" for c in campos):
            avisos.append("Nenhum campo foi classificado como valor; o cubo precisa de ao menos um.")
        ordem = {c["coluna"]: i for i, c in enumerate(s["colunas"])}
        campos.sort(key=lambda c: ordem[c["coluna"]])
        lista = lambda k, n: [x for x in (d.get(k) or []) if isinstance(x, (dict, str))][:n]  # noqa: E731
        if aguardando:
            aguardando["status"] = "incorporada"
        ja = {_norm(x["pergunta"]) for r in s.get("rodadas") or [] for x in r["respostas"] if x["resposta"]} if aguardando else set()
        perguntas = [q for q in dict.fromkeys(map(_pergunta, lista("perguntas", 30))) if q and _norm(q) not in ja]
        s["catalogo"] = {"status": "proposto", "marca": marca, "recebido_em": _agora(), "origem": body.get("origem") or "manual",
                         "assunto": str(d.get("assunto") or s["assunto"])[:120], "resumo": str(d.get("resumo") or "")[:2000],
                         "grao": str(d.get("grao") or "")[:500], "campos": campos,
                         "medidas_sugeridas": lista("medidas_sugeridas", 20), "hierarquias": lista("hierarquias", 10),
                         "regras_de_negocio": lista("regras_de_negocio", 30), "perguntas": perguntas,
                         "avisos": avisos}
        return _salvar(pid, s)


def _ajustar(cat: dict, campos) -> None:
    """Aplica as correções do usuário e registra quais atributos ele mudou."""
    ajustes = {a.get("coluna"): a for a in (campos or []) if isinstance(a, dict)}
    for c in cat["campos"]:
        a = ajustes.get(c["coluna"])
        if not a:
            continue
        antes = dict(c)
        if a.get("tipo") in TIPOS:
            c["tipo"] = a["tipo"]
        for k in ("nome_claro", "dimensao", "definicao"):
            if k in a:
                c[k] = str(a[k] or "").strip()[:600 if k == "definicao" else 120]
        if c["tipo"] not in ("codigo", "descricao", "documento"):
            c["dimensao"] = ""
        elif not c["dimensao"]:
            raise ValueError(f"Informe a dimensão de {c['coluna']}")
        mudou = [k for k in ("tipo", "dimensao", "nome_claro") if c[k] != antes[k]]
        if mudou:
            c["corrigido"] = sorted({*antes.get("corrigido", []), *mudou})


def aprovar_catalogo(pid: str, sid: str, body: dict) -> dict:
    """Usuário revisou: grava ajustes, aprova e ensina a memória do projeto."""
    with LOCK:
        s = carregar(pid, sid)
        cat = s.get("catalogo")
        if not cat:
            raise ValueError("Ainda não há catálogo recebido")
        _ajustar(cat, body.get("campos"))
        if not any(c["tipo"] == "valor" for c in cat["campos"]):
            raise ValueError("Classifique ao menos um campo como valor")
        if body.get("confirm") is not True:
            raise ValueError("Confirme a aprovação do catálogo")
        if "respostas" in body or "complemento" in body:  # digitado e não enviado ao Claude: fica guardado
            _guardar_respostas(s, body)
        cat.update(status="aprovado", aprovado_em=_agora(), aprovado_por=str(body.get("by") or "")[:80])
        mem = memoria(pid)
        for c in cat["campos"]:
            mem["campos"][_norm(c["coluna"])] = {k: c[k] for k in ("coluna", "nome_claro", "conceito", "definicao", "tipo", "dimensao")} | {"sessao": sid}
        mem["contextos"] = [x for x in mem.get("contextos", []) if x.get("sessao") != sid] + [
            {"sessao": sid, "assunto": cat["assunto"], "resumo": cat["resumo"], "grao": cat["grao"]}]
        _gravar(_pasta(pid) / "catalogo.json", mem)
        s["etapa"] = "cubo"
        return _salvar(pid, s)


# ---------------------------------------------------------------- 6. cubo a partir do catálogo
def _aplicar_catalogo(man: dict, cat: dict) -> None:
    """Traduz o catálogo aprovado em mapeamento do cubo (papel, chave, grupo e parte de cada coluna)."""
    from core.cube.profile import agrupar, chave
    por_col = {c["coluna"]: c for c in cat["campos"]}
    # colunas ignoradas numa construção anterior saem do mapeamento; voltam para poder ser corrigidas
    presentes = {m["coluna"] for m in man["mapping"]}
    da_fonte = [p.get("coluna") for p in (man.get("profile") or [])]
    for col in da_fonte:
        if col in por_col and col not in presentes:
            man["mapping"].append({"coluna": col, "key": "", "label": por_col[col].get("nome_claro") or col, "papel": "ignorar"})
    ordem = {c: i for i, c in enumerate(da_fonte)}
    man["mapping"].sort(key=lambda m: ordem.get(m["coluna"], len(ordem)))
    usados = set()
    for m in man["mapping"]:
        c = por_col.get(m["coluna"])
        if not c:
            usados.add(m["key"])
            continue
        t = c["tipo"]
        papel = {"valor": "medida", "data": "tempo", "codigo": "dimensao", "descricao": "dimensao",
                 "documento": "chave", "nao_usar": "ignorar"}[t]
        # conceito do pacote de domínio só vale se o papel não mudou; senão, chave nova pelo catálogo
        m["conceito"] = m.get("conceito") if papel == m.get("papel") else None
        if not m["conceito"]:
            base = chave(c["nome_claro"] if t in ("valor", "data", "nao_usar") else (c["dimensao"] + ("_codigo" if t == "codigo" else "")))
            k, n = base, 2
            while k in usados:
                k, n = f"{base}_{n}", n + 1
            m["key"] = k
        usados.add(m["key"])
        m["papel"] = papel
        m["grupo"] = c["dimensao"] or None
        m["parte"] = "codigo" if t in ("codigo", "documento") else "descricao" if t == "descricao" else None
        m["editor"] = papel in ("dimensao", "tempo")
        if t in ("valor", "data"):
            m["label"] = c["nome_claro"]
        m["confianca"] = None
        m["motivo"] = ("catálogo: " + (c.get("definicao") or c.get("conceito") or "") + (f" [{c['evidencia']}]" if c.get("evidencia") else ""))[:200]
    agrupar(man["mapping"], man.get("profile"))
    for m in man["mapping"]:  # agrupar refaz o rótulo da data pelo nome técnico; vale o nome claro do catálogo
        c = por_col.get(m["coluna"])
        if c and c["tipo"] == "data" and c.get("nome_claro"):
            m["label"] = c["nome_claro"]


def criar_cubo(pid: str, sid: str, body: dict) -> dict:
    """Monta o cubo do catálogo aprovado. Se a sessão já tem cubo e a limpeza não mudou,
    reconstrói o MESMO cubo (mesmo id) com o catálogo corrigido, sem criar cópias."""
    import bi_cube_api as api
    from core import cube
    from core.cube import builder
    s = carregar(pid, sid)
    cat = s.get("catalogo") or {}
    if cat.get("status") != "aprovado":
        raise ValueError("Aprove o catálogo antes de criar o cubo")
    anterior = (s.get("cubo") or {}).get("id")
    man = None
    if anterior and not body.get("novo") and (s.get("cubo") or {}).get("regras", s.get("regras") or {}) == (s.get("regras") or {}):
        try:
            man = builder.carregar(pid, anterior)
        except (KeyError, FileNotFoundError, ValueError):
            man = None
    if man is None:
        import bi_atualizar
        em_uso = bi_atualizar.tabela_em_uso(pid, s)
        man = api.de_fonte(pid, {"analysis_ids": [o["analysis_id"] for o in s["origem"] if o.get("ativa", True)], "name": body.get("name") or s["nome"],
                                 "pack": body.get("pack") or None, "regras": s.get("regras") or {}}, em_uso)
    _aplicar_catalogo(man, cat)
    man["teach_session"] = sid
    builder._gravar_json(builder.pasta(pid, man["id"]) / "manifest.json", man)
    if body.get("build", True):
        man = cube.construir(pid, man["id"], man["mapping"])
    with LOCK:
        s = carregar(pid, sid)
        s["cubo"] = {"id": man["id"], "criado_em": (s.get("cubo") or {}).get("criado_em") if (s.get("cubo") or {}).get("id") == man["id"] else _agora(),
                     "atualizado_em": _agora(), "regras": s.get("regras") or {},
                     "reconstrucoes": ((s.get("cubo") or {}).get("reconstrucoes", 0) + 1) if (s.get("cubo") or {}).get("id") == man["id"] else 0}
        _salvar(pid, s)
    return man


def corrigir_cubo(pid: str, sid: str, body: dict) -> dict:
    """Correção feita na etapa 6: grava os ajustes no catálogo (e na memória do projeto)
    e reconstrói o mesmo cubo. Pode ser repetida quantas vezes for preciso."""
    if not (body.get("campos") or []):
        raise ValueError("Nenhuma correção informada")
    s = aprovar_catalogo(pid, sid, {"campos": body.get("campos"), "confirm": True, "by": body.get("by")})
    man = criar_cubo(pid, sid, {})
    return {"sessao": carregar(pid, sid), "cubo": man}
