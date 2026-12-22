"""Dimensão Tempo única do cubo: uma tabela dim_tempo, com uma chave por período.

- Cada linha da fato guarda só a chave do MENOR período que a origem informa (dia, mês, bimestre,
  trimestre, quadrimestre, semestre ou ano). Tudo o que está acima do dia é atributo da dimensão.
- A tabela tem uma linha para cada dia e também uma linha para cada período maior: uma fato
  quadrimestral aponta direto para a linha do 1º quadrimestre, sem inventar um dia.
- Várias datas na mesma fato (empenho, liquidação, pagamento) são várias chaves para a MESMA tabela.
- Hora e minuto não entram aqui: um fato com hora pede uma dimensão Hora própria.

Data em partes: Ano, Mês e Dia em colunas separadas viram uma data só.

Vale para qualquer assunto. As partes são reconhecidas pelos valores (2022; fev, fevereiro,
2 ou "02 - Fevereiro"; 8), com o nome da coluna como desempate. Colunas de datas diferentes
("Ano Empenho"/"Mês Empenho" e "Ano Pagamento"/"Mês Pagamento") formam datas diferentes.
"""
from __future__ import annotations

import re
from calendar import monthrange
from datetime import date

from . import packs
from .profile import data_iso, numero

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES_EXTENSO = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
                 "novembro", "dezembro"]
NOMES = {"ano": {"ano", "exercicio"}, "mes": {"mes", "competencia"}, "dia": {"dia"},
         "bimestre": {"bimestre"}, "trimestre": {"trimestre"}, "quadrimestre": {"quadrimestre"}, "semestre": {"semestre"}}
LIGACAO = {"de", "do", "da", "dos", "das"}
PERIODOS = {"bimestre": ("B", 6), "trimestre": ("T", 4), "quadrimestre": ("Q", 3), "semestre": ("S", 2)}
ORDEM = ("ano", "mes", "dia", *PERIODOS)


def _inteiro(v: str) -> int | None:
    n = numero(v)
    return int(n) if n is not None and n == int(n) else None


def ano(v: str) -> int | None:
    n = _inteiro(v)
    return n if n is not None and 1900 <= n <= 2100 else None


def mes(v: str) -> int | None:
    n = _inteiro(v)
    if n is not None:
        return n if 1 <= n <= 12 else None
    for p in re.findall(r"[a-z]+", packs.norm(v)):
        if p in MESES:
            return MESES.index(p) + 1
        if p in MESES_EXTENSO:
            return MESES_EXTENSO.index(p) + 1
    return None


def dia(v: str) -> int | None:
    n = _inteiro(v)
    return n if n is not None and 1 <= n <= 31 else None


def _periodo(maximo: int):
    def f(v: str) -> int | None:
        """2, "2º bimestre", "2o Bim"."""
        m = re.match(r"\s*0?(\d)(?![\d,.])", str(v))
        n = int(m.group(1)) if m else 0
        return n if 1 <= n <= maximo else None
    return f


PERIODO_ISO = re.compile(r"(19|20)\d{2}(-(0[1-9]|1[0-2])|-B[1-6]|-T[1-4]|-Q[1-3]|-S[12])?")


def data_ou_periodo(v: str) -> str:
    """Data completa em ISO, ou período ("2022-02", "2022-Q1", "2022"), ou "" se não existir."""
    s = str(v).strip()
    d = data_iso(s)
    if d:
        try:
            return date.fromisoformat(d).isoformat()
        except ValueError:  # ex.: 31/02/2022
            return ""
    return s if PERIODO_ISO.fullmatch(s) else ""


LER = {"ano": ano, "mes": mes, "dia": dia, **{p: _periodo(n) for p, (_l, n) in PERIODOS.items()}}


def _palavras(coluna: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", packs.norm(coluna))


def _parte(coluna: str, valores: list[str]) -> str | None:
    """ano, mes, dia ou None (data completa ou não reconhecida)."""
    vals = [v for v in valores if v.strip()]
    if not vals or sum(data_iso(v) is not None for v in vals) > len(vals) / 2:
        return None
    serve = [p for p in ORDEM if sum(LER[p](v) is not None for v in vals) >= 0.9 * len(vals)]
    nome = set(_palavras(coluna))
    for p in serve:
        if nome & NOMES[p]:
            return p
    if "ano" in serve:
        return "ano"
    if "mes" in serve and any(_inteiro(v) is None for v in vals):  # nomes de mês não deixam dúvida
        return "mes"
    return None  # número pequeno sem nome que ajude: não adivinha


def partes(colunas: list[str], linhas: list[list[str]], idx: dict[str, int]) -> list[dict]:
    """Agrupa as colunas de tempo que descrevem a mesma data:
    [{"parts": {"ano": col, "mes": col, "dia": col}, "columns": [todas as colunas do grupo], "data": None}].
    Se já existe uma data completa que diz o mesmo (Data + Ano + Mês), "data" é essa coluna."""
    passo = max(1, len(linhas) // 5000)
    amostra = linhas[::passo]
    achadas = {}
    for c in colunas:
        p = _parte(c, [r[idx[c]] for r in amostra])
        if p:
            achadas[c] = p
    grupos: dict[tuple, dict] = {}
    todos_nomes = set().union(*NOMES.values())
    for c, p in achadas.items():
        resto = tuple(w for w in _palavras(c) if w not in todos_nomes and w not in LIGACAO)
        g = grupos.setdefault(resto, {"parts": {}, "columns": [], "resto": set(resto)})
        g["columns"].append(c)
        g["parts"].setdefault(p, c)  # mês em número e em texto: vale a primeira
    # partes sem ano ("Dia", "Mês") pertencem ao único ano existente
    com_ano = [g for g in grupos.values() if "ano" in g["parts"]]
    if len(com_ano) == 1:
        for g in grupos.values():
            if g is not com_ano[0]:
                com_ano[0]["columns"] += g["columns"]
                for p, c in g["parts"].items():
                    com_ano[0]["parts"].setdefault(p, c)
    completas = [c for c in colunas if c not in achadas]
    out = []
    for g in com_ano:
        ps = {p: g["parts"][p] for p in ORDEM if p in g["parts"]}
        g = {"parts": ps, "columns": [c for c in ps.values()] + [c for c in g["columns"] if c not in ps.values()], "data": None, "resto": g["resto"]}
        f = montar(ps, idx)
        for c in completas:
            if not g["resto"] <= set(_palavras(c)):  # "Ano Pagamento" não é a "Data Liquidação", mesmo se coincidir
                continue
            pares = [(data_ou_periodo(r[idx[c]]), f(r)) for r in linhas]
            pares = [(d, x) for d, x in pares if d and x]
            if len(pares) >= 0.9 * len(linhas) and all(_contem(x, d) for d, x in pares):
                g["data"] = c
                break
        out.append(g)
    return out


def _contem(periodo: str, dia_: str) -> bool:
    """O dia cai dentro do período? ("2022-Q1" contém "2022-03-04")."""
    return len(dia_) == 10 and periodo in {dia_, dia_[:7], dia_[:4], *(
        f"{dia_[:4]}-{letra}{(int(dia_[5:7]) - 1) * n // 12 + 1}" for letra, n in PERIODOS.values())}


def rotulo(grupo: dict, labels: dict[str, str]) -> str:
    """"Ano do pagamento" → "Data do pagamento"; "Ano" → "Data"."""
    m = re.match(r"\s*(ano|exerc[ií]cio)\b\s*(.*)$", labels.get(grupo["ano"], ""), re.I)
    return ("Data " + m.group(2)).strip() if m else "Data"


def montar(ps: dict, idx: dict[str, int]):
    """Função linha → menor período informado: "2022-02-08", "2022-02", "2022-Q1", "2022" ou "" (inválido)."""
    ja, jm, jd = (idx[ps[p]] if p in ps else None for p in ("ano", "mes", "dia"))
    per = next(((idx[ps[p]], p) for p in PERIODOS if p in ps), None)

    def f(r) -> str:
        a = ano(r[ja])
        if a is None:
            return ""
        if jm is None:
            if per is None:
                return f"{a:04d}"
            n = LER[per[1]](r[per[0]])
            return f"{a:04d}-{PERIODOS[per[1]][0]}{n}" if n else ""
        m = mes(r[jm])
        if m is None:
            return ""
        if jd is None:
            return f"{a:04d}-{m:02d}"
        d = dia(r[jd])
        try:
            return date(a, m, d).isoformat() if d else ""
        except ValueError:  # ex.: 31 de fevereiro
            return ""
    return f


# ---------------------------------------------------------------- dimensão Tempo
SEM_DATA = "(sem data)"
SEM_CHAVE = 0
SEMANA = ["2-segunda", "3-terça", "4-quarta", "5-quinta", "6-sexta", "7-sábado", "1-domingo"]
# (sufixo da coluna, rótulo, vai aos filtros do editor, é período sem o ano — para comparar anos)
NIVEIS = [("ano", "Ano", True, False), ("semestre", "Semestre", True, False), ("quadrimestre", "Quadrimestre", True, False),
          ("trimestre", "Trimestre", True, False), ("bimestre", "Bimestre", True, False), ("mes", "Mês", True, False),
          ("semana", "Semana", False, False),
          ("semestredoano", "Semestre (1º–2º)", False, True), ("quadrimestredoano", "Quadrimestre (1º–3º)", False, True),
          ("trimestredoano", "Trimestre (1º–4º)", False, True), ("bimestredoano", "Bimestre (1º–6º)", False, True),
          ("mesdoano", "Mês (jan–dez)", False, True), ("diadomes", "Dia (1–31)", False, True),
          ("diadasemana", "Dia da semana", False, True)]
SUFIXOS = [n[0] for n in NIVEIS]
RE_NIVEL = re.compile(r"_(" + "|".join(SUFIXOS) + r")$")
COLUNAS = ["tempo_key", "nivel", "periodo", "nome"] + SUFIXOS
_BASE_PERIODO = {"S": 2000, "Q": 3000, "T": 4000, "B": 6000}


def chave_tempo(p: str) -> int:
    """Chave legível e estável: dia 20220208, mês 20220200, 1º quadrimestre 20223001, ano 20220000, sem data 0."""
    if not p:
        return SEM_CHAVE
    a = int(p[:4]) * 10000
    if len(p) == 4:
        return a
    if p[5].isalpha():
        return a + _BASE_PERIODO[p[5]] + int(p[6])
    return a + int(p[5:7]) * 100 + (int(p[8:10]) if len(p) == 10 else 0)


def linha_dim(p: str) -> tuple:
    """Linha da dim_tempo. Um período maior só tem os atributos que o contêm por inteiro."""
    v = dict.fromkeys(SUFIXOS, SEM_DATA)
    if not p:
        return (SEM_CHAVE, "sem data", "", SEM_DATA, *v.values())
    a, nivel, nome = p[:4], "ano", p[:4]
    v["ano"] = a

    def por(nome_, n):
        v[nome_], v[nome_ + "doano"] = f"{a} · {n}º {nome_}", f"{n}º {nome_}"
    if len(p) > 4 and p[5].isalpha():
        nivel = next(k for k, (letra, _n) in PERIODOS.items() if letra == p[5])
        n, total = int(p[6]), PERIODOS[nivel][1]
        for k, (_l, t) in PERIODOS.items():
            if total % t == 0:  # bimestre cabe em quadrimestre e semestre; trimestre cabe em semestre
                por(k, (n - 1) * t // total + 1)
        nome = v[nivel]
    elif len(p) > 4:
        m = int(p[5:7])
        for k, (_l, t) in PERIODOS.items():
            por(k, (m - 1) * t // 12 + 1)
        v["mes"], v["mesdoano"] = p[:7], p[5:7]
        nivel, nome = "mês", f"{MESES[m - 1]}/{a}"
        if len(p) == 10:
            d = date.fromisoformat(p)
            sa, sn, sd = d.isocalendar()
            v["semana"], v["diadomes"], v["diadasemana"] = f"{sa:04d} · semana {sn:02d}", p[8:], SEMANA[sd - 1]
            nivel, nome = "dia", d.strftime("%d/%m/%Y")
    return (chave_tempo(p), nivel, p, nome, *v.values())


def linhas_dim(usados: set[str]) -> list[tuple]:
    """Calendário completo dos anos usados (todos os dias e todos os períodos) mais o membro "sem data".
    Anos absurdos (9999, 0202) não esticam o calendário: aí entram só os anos que aparecem."""
    anos = sorted({int(p[:4]) for p in usados if p})
    if anos and anos[-1] - anos[0] <= 100:
        anos = list(range(anos[0], anos[-1] + 1))
    ps = {""} | set(usados)
    for a in anos:
        ps.add(f"{a:04d}")
        ps |= {f"{a:04d}-{letra}{n}" for letra, t in PERIODOS.values() for n in range(1, t + 1)}
        for m in range(1, 13):
            ps.add(f"{a:04d}-{m:02d}")
            for d in range(1, monthrange(a, m)[1] + 1):
                ps.add(f"{a:04d}-{m:02d}-{d:02d}")
    return sorted(linha_dim(p) for p in ps)
