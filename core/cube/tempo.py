"""Data em partes: Ano, Mês e Dia em colunas separadas viram uma data só.

Vale para qualquer assunto. As partes são reconhecidas pelos valores (2022; fev, fevereiro,
2 ou "02 - Fevereiro"; 8), com o nome da coluna como desempate. Colunas de datas diferentes
("Ano Empenho"/"Mês Empenho" e "Ano Pagamento"/"Mês Pagamento") formam datas diferentes.
"""
from __future__ import annotations

import re
from datetime import date

from . import packs
from .profile import data_iso, numero

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES_EXTENSO = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
                 "novembro", "dezembro"]
NOMES = {"ano": {"ano", "exercicio"}, "mes": {"mes", "competencia"}, "dia": {"dia"}}
LIGACAO = {"de", "do", "da", "dos", "das"}
ORDEM = ("ano", "mes", "dia")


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


def data_ou_periodo(v: str) -> str:
    """Data completa em ISO, ou o período já em ISO ("2022-02", "2022"), ou ""."""
    s = str(v).strip()
    return data_iso(s) or (s if re.fullmatch(r"(19|20)\d{2}(-(0[1-9]|1[0-2]))?", s) else "")


LER = {"ano": ano, "mes": mes, "dia": dia}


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
    """Agrupa as colunas de tempo que são partes de uma data: [{"ano": col, "mes": col, "dia": col}]."""
    passo = max(1, len(linhas) // 5000)
    achadas = {}
    for c in colunas:
        p = _parte(c, [r[idx[c]] for r in linhas[::passo]])
        if p:
            achadas[c] = p
    grupos: dict[tuple, dict] = {}
    todos_nomes = set().union(*NOMES.values())
    for c, p in achadas.items():
        resto = tuple(w for w in _palavras(c) if w not in todos_nomes and w not in LIGACAO)
        g = grupos.setdefault(resto, {})
        if p in g:  # duas colunas para a mesma parte (ex.: mês em número e em texto): vale a primeira
            continue
        g[p] = c
    # partes sem ano ("Dia", "Mês") pertencem ao único ano existente
    com_ano = [g for g in grupos.values() if "ano" in g]
    if len(com_ano) == 1:
        for g in grupos.values():
            if "ano" not in g:
                for p, c in g.items():
                    com_ano[0].setdefault(p, c)
    # dia sem mês não localiza uma data
    return [{p: g[p] for p in ORDEM if p in g and (p != "dia" or "mes" in g)} for g in com_ano]


def rotulo(grupo: dict, labels: dict[str, str]) -> str:
    """"Ano do pagamento" → "Data do pagamento"; "Ano" → "Data"."""
    m = re.match(r"\s*(ano|exerc[ií]cio)\b\s*(.*)$", labels.get(grupo["ano"], ""), re.I)
    return ("Data " + m.group(2)).strip() if m else "Data"


def montar(grupo: dict, idx: dict[str, int]):
    """Função linha → "2022-02-08", "2022-02" (sem dia), "2022" (só ano) ou "" (parte inválida)."""
    ja, jm, jd = (idx[grupo[p]] if p in grupo else None for p in ORDEM)

    def f(r) -> str:
        a = ano(r[ja])
        if a is None:
            return ""
        if jm is None:
            return f"{a:04d}"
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
