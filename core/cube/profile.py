"""Leitura, perfil e proposta de papéis das colunas de qualquer tabela.

Não usa IA nem envia dados para fora: tudo é determinístico e rápido.
A proposta (dimensão, medida, tempo, chave, degenerada) é um ponto de
partida para revisão humana — a IA opcional pode refiná-la depois.
"""
from __future__ import annotations

import csv
import io
import re
from difflib import SequenceMatcher
from pathlib import Path

from . import packs

MAX_DISTINCT = 100_000
NUM_US = re.compile(r"^-?\d+(\.\d+)?$")
NUM_BR = re.compile(r"^-?\d{1,3}(\.\d{3})*(,\d+)?$|^-?\d+,\d+$")
DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})|^(\d{4})-(\d{2})-(\d{2})")
YEAR_RE = re.compile(r"^(19|20)\d{2}$")
MONEY_HINT = re.compile(r"(^|[^a-z])(valor|vl|vlr|total|saldo|montante|quantia|preco|custo|salario|remuneracao|bruto|liquido|desconto|empenhad|liquidad|pago)")


def ler_texto(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("Codificação do arquivo não reconhecida")


def ler_tabela(path: str | Path) -> tuple[list[str], list[list[str]]]:
    texto = ler_texto(Path(path).read_bytes())
    amostra = texto[:20000]
    sep = max([";", ",", "\t", "|"], key=amostra.count)
    leitor = csv.reader(io.StringIO(texto), delimiter=sep)
    try:
        cab = [c.strip() for c in next(leitor)]
    except StopIteration as exc:
        raise ValueError("Arquivo vazio") from exc
    if len(cab) < 2 or len(set(cab)) != len(cab):
        raise ValueError("Cabeçalho inválido: são necessárias ao menos 2 colunas com nomes distintos")
    linhas = [r for r in leitor if any(x.strip() for x in r)]
    return cab, [(r + [""] * len(cab))[: len(cab)] for r in linhas]


def numero(v: str) -> float | None:
    s = str(v).strip()
    if not s:
        return None
    if NUM_US.match(s):
        return float(s)
    if NUM_BR.match(s):
        return float(s.replace(".", "").replace(",", "."))
    return None


def data_iso(v: str) -> str | None:
    m = DATE_RE.match(str(v).strip())
    if not m:
        return None
    if m.group(1):
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return f"{m.group(4)}-{m.group(5)}-{m.group(6)}"


def _doc_like(v: str) -> bool:
    d = re.sub(r"\D", "", v)
    return len(d) in (11, 14) and len(re.sub(r"[\d.\-/ ]", "", v)) == 0


def perfil(colunas: list[str], linhas: list[list[str]]) -> list[dict]:
    out = []
    n = len(linhas)
    for j, nome in enumerate(colunas):
        vals = [r[j].strip() for r in linhas if r[j].strip()]
        distintos = set()
        for v in vals:
            distintos.add(v)
            if len(distintos) >= MAX_DISTINCT:
                break
        amostra = vals[:2000]
        conta = lambda f: sum(1 for v in amostra if f(v)) / max(len(amostra), 1)  # noqa: E731
        out.append({
            "coluna": nome,
            "nulos_pct": round(100 * (n - len(vals)) / max(n, 1), 1),
            "distintos": len(distintos),
            "numerico_pct": round(100 * conta(lambda v: numero(v) is not None), 1),
            "decimal_pct": round(100 * conta(lambda v: bool(re.search(r"[.,]\d{1,2}$", v))), 1),
            "data_pct": round(100 * conta(lambda v: data_iso(v) is not None), 1),
            "ano_pct": round(100 * conta(lambda v: bool(YEAR_RE.match(v))), 1),
            "documento_pct": round(100 * conta(_doc_like), 1),
            "amostras": list(dict.fromkeys(amostra))[:5],
        })
    return out


def chave(nome: str) -> str:
    k = re.sub(r"[^a-z0-9]+", "_", packs.norm(nome)).strip("_") or "coluna"
    return ("c_" + k if k[0].isdigit() else k)[:60]


def _sim(nome: str, sinonimos: list[str]) -> float:
    n = packs.norm(nome).replace("_", " ")
    melhor = 0.0
    for s in sinonimos:
        if n == s:
            return 1.0
        r = SequenceMatcher(None, n, s).ratio()
        if s in n.split() or n in s:
            r = max(r, 0.85)
        melhor = max(melhor, r)
    return melhor


def _papel_generico(p: dict, linhas_total: int) -> tuple[str, int, str]:
    nome = packs.norm(p["coluna"])
    if p["data_pct"] >= 90:
        return "tempo", 95, "valores em formato de data"
    if p["ano_pct"] >= 95:
        return "dimensao", 90, "valores de ano"
    if p["documento_pct"] >= 90:
        return "chave", 90, "parece CPF/CNPJ: será mascarado e não vai para o editor"
    if p["numerico_pct"] >= 95:
        if p["decimal_pct"] >= 50 or MONEY_HINT.search(nome):
            return "medida", 90, "numérico com casas decimais ou nome de valor"
        if p["distintos"] <= 60:
            return "dimensao", 60, "código numérico com poucos valores"
        return "degenerada", 55, "código numérico com muitos valores distintos"
    if p["distintos"] > max(2000, 0.5 * linhas_total):
        return "degenerada", 70, "texto quase único por linha"
    return "dimensao", 80, "texto categórico"


ID_HINT = re.compile(r"^(n|no|num|numero|nr|cod|codigo|id|identificador|seq|sequencial)\b")


def _nota(p: dict, c: dict, papel_gen: str) -> float:
    """Afinidade coluna x conceito. O nome manda; o padrão dos valores só confirma.
    Um conceito de medida nunca vai para coluna de identificação (Número/Código...)."""
    nome = _sim(p["coluna"], c["sinonimos"])
    if c["papel"] == "medida":
        if papel_gen != "medida" or ID_HINT.search(packs.norm(p["coluna"])):
            return 0.0
        val = 1.0
    elif c.get("padrao") and p["amostras"]:
        val = sum(bool(re.search(c["padrao"], str(a))) for a in p["amostras"]) / len(p["amostras"])
    else:
        val = 0.6 if p["numerico_pct"] < 20 else 0.2
    if nome < 0.75 and not (c.get("padrao") and val >= 0.8 and nome >= 0.5):
        return 0.0
    return 0.65 * nome + 0.35 * val


def propor(perfis: list[dict], linhas_total: int, pack_id: str | None = None) -> list[dict]:
    pack = packs.obter(pack_id)
    gen = [_papel_generico(p, linhas_total) for p in perfis]
    # atribuição global 1:1 pela melhor afinidade (a ordem das colunas não importa)
    pares = sorted(((_nota(p, c, g[0]), i, c) for i, (p, g) in enumerate(zip(perfis, gen))
                    for c in pack["conceitos"]), key=lambda x: -x[0])
    escolha: dict[int, tuple[float, dict]] = {}
    usados: set[str] = set()
    for nota, i, c in pares:
        if nota < 0.6:
            break
        if i in escolha or c["id"] in usados:
            continue
        escolha[i] = (nota, c)
        usados.add(c["id"])
    proposta = []
    for i, p in enumerate(perfis):
        papel, conf, motivo = gen[i]
        conceito, rotulo = None, p["coluna"]
        if i in escolha:
            nota, c = escolha[i]
            conceito, rotulo = c["id"], c["nome"]
            papel, conf = c["papel"], round(nota * 100)
            motivo = f"conceito do pacote {pack['nome']}"
        proposta.append({"coluna": p["coluna"], "key": conceito or chave(p["coluna"]), "label": rotulo,
                         "papel": papel, "conceito": conceito, "confianca": conf, "motivo": motivo,
                         "editor": papel in ("dimensao", "tempo") and p["distintos"] <= 200})
    # chaves únicas
    vistas: dict[str, int] = {}
    for m in proposta:
        k = m["key"]
        if k in vistas:
            vistas[k] += 1
            m["key"] = f"{k}_{vistas[k]}"
        else:
            vistas[k] = 1
    return proposta
