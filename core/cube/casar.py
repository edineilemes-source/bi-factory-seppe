"""Casar nomes da mesma coisa escritos de forma diferente em dois cubos (ex.: unidade gestora).

"SEMADI" = "Secretaria Municipal de Administração e Inovação - SEMADI" = "SEC. MUN. DE ADMINISTRACAO E INOVACAO".
Ordem: nome igual, sigla igual, nome igual sem a sigla, nome muito parecido (só se houver um candidato claro).
O usuário pode corrigir qualquer par; o que ele escolhe vale sobre o automático.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

MAX_NOMES = 2000
ABREV = {"sec": "secretaria", "secr": "secretaria", "mun": "municipal", "munic": "municipal", "inst": "instituto", "fund": "fundacao",
         "adm": "administracao", "dep": "departamento", "depto": "departamento", "ag": "agencia", "esp": "especial"}
VAZIAS = {"de", "da", "do", "das", "dos", "e", "a", "o", "para", "em"}


def _limpo(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))


def _junto(s: str) -> str:
    return re.sub(r"[\W_]+", "", _limpo(s))


def _palavras(s: str) -> str:
    return " ".join(ABREV.get(p, p) for p in re.findall(r"[a-z0-9]+", _limpo(s)) if p not in VAZIAS)


def partes(v: str) -> tuple[str, str]:
    """(nome sem a sigla, sigla), já normalizados para comparar."""
    v = re.sub(r"\s+", " ", v).strip()
    m = re.fullmatch(r"(.*\S)\s*\(([^()]{2,18})\)", v) or re.fullmatch(r"(.*?\S)\s+[-–—/]\s*([^-–—/]{0,18})", v)
    if m and len(m[1]) > len(m[2]):
        return _palavras(m[1]), _junto(m[2])
    if len(v) <= 14 and " " not in v:
        return "", _junto(v)
    return _palavras(v), ""


def sao_nomes(valores) -> bool:
    """Campo de texto com poucos valores (e não número ou código)?"""
    vs = [v for v in valores if v]
    return 0 < len(vs) <= MAX_NOMES and sum(1 for v in vs if len(re.findall(r"[^\W\d_]", v)) >= 2 and not re.search(r"\d{3}", v)) >= 0.8 * len(vs)


def casar(a: list[str], b: list[str], manual: dict | None = None) -> dict:
    """a, b: valores distintos de cada lado. manual: {valor de a: valor de b, ou "" para nenhum}.
    Devolve {"a": {valor: grupo}, "b": {valor: grupo}, "pares": [...], "sem": [...]}; grupo None = sem par."""
    manual = {k: v for k, v in (manual or {}).items() if k in a}
    pb = {v: partes(v) for v in b}
    pa = {v: partes(v) for v in a}
    # do lado b, grafias da mesma unidade formam um grupo só
    grupo, por = {}, {}
    for v, (nome, sigla) in pb.items():
        chaves = [("j", _junto(v))] + ([("s", sigla)] if sigla else []) + ([("n", nome)] if nome else [])
        g = next((por[c] for c in chaves if c in por), v)
        grupo[v] = g
        for c in chaves:
            por.setdefault(c, g)
    out, pares, sem = {}, [], []
    for v in a:
        nome, sigla = pa[v]
        if v in manual:
            g, como = (grupo.get(manual[v]), "escolhido por você") if manual[v] else (None, "")
        else:
            g, como = por.get(("j", _junto(v))), "nome igual"
            if g is None and sigla:
                g, como = por.get(("s", sigla)), "mesma sigla"
            if g is None and nome:
                g, como = por.get(("n", nome)), "mesmo nome, sigla diferente"
            if g is None and len(nome) >= 8:
                notas = {}
                for x, (nb, _s) in pb.items():
                    if nb:
                        notas[grupo[x]] = max(notas.get(grupo[x], 0), SequenceMatcher(None, nome, nb).ratio())
                top = sorted(notas.items(), key=lambda t: -t[1])[:2]
                if top and top[0][1] >= 0.88 and (len(top) < 2 or top[0][1] - top[1][1] >= 0.05):
                    g, como = top[0][0], "nome parecido"
        out[v] = g
        if g is None:
            sem.append(v)
        else:
            pares.append({"a": v, "b": g, "como": como})
    return {"a": out, "b": grupo, "pares": pares, "sem": sem}
