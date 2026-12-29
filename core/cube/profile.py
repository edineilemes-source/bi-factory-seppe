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
    # o mesmo texto (UG, contrato, "0"…) é guardado uma vez só: com 1 milhão de linhas economiza muita memória
    n, vistos, linhas = len(cab), {}, []
    for r in leitor:
        if any(x.strip() for x in r):
            if len(vistos) > 300_000:
                vistos = {}
            r = [vistos.setdefault(x, x) for x in r[:n]]
            linhas.append(r if len(r) == n else r + [""] * (n - len(r)))
    return cab, linhas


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


PREFIXO_CODIGO = re.compile(r"^(n|no|nr|num|numero|cd|cod|codigo|id|identificador|seq|sequencial|sigla)\b\s*(de |do |da |dos |das )?")
PREFIXO_DESCRICAO = re.compile(r"^(nome|nm|descricao|desc|ds|denominacao|titulo)\b\s*(de |do |da |dos |das )?")


def grupo_de(coluna: str) -> tuple[str, str]:
    """Nome da dimensão e parte (codigo/descricao) a partir do nome da coluna.
    'Código Unidade Gestora' -> ('Unidade Gestora', 'codigo');
    'Nome Unidade Gestora'   -> ('Unidade Gestora', 'descricao');
    'Contrato_Mestre'        -> ('Contrato Mestre', '')."""
    original = re.sub(r"[_\s]+", " ", str(coluna)).strip()
    n = packs.norm(original)
    for rx, parte in ((PREFIXO_CODIGO, "codigo"), (PREFIXO_DESCRICAO, "descricao")):
        m = rx.match(n)
        if m and m.end() < len(n):
            palavras = original.split(" ")
            resto = " ".join(palavras[len(n[:m.end()].split()):]).strip()
            return (resto[:1].upper() + resto[1:]) if resto else original, parte
    return original, ""


def agrupar(mapa: list[dict], perfis: list[dict] | None = None) -> list[dict]:
    """Organiza as colunas como o usuário pensa: cada campo pertence a uma dimensão
    (Unidade Gestora, Empenho, Tempo...) e é o código ou a descrição dela.
    Preenche grupo/parte que faltarem e refaz os rótulos a partir do grupo."""
    num = {p["coluna"]: p.get("numerico_pct", 0) for p in (perfis or [])}
    for m in mapa:
        if m["papel"] == "tempo":
            m["grupo"], m["parte"] = m.get("grupo") or "Tempo", "data"
            m["label"] = re.sub(r"[_\s]+", " ", m["coluna"]).strip()
        elif m["papel"] in ("dimensao", "degenerada", "chave"):
            g, parte = grupo_de(m["coluna"])
            m["grupo"] = m.get("grupo") or g
            if m.get("parte") not in ("codigo", "descricao"):
                m["parte"] = parte or ("codigo" if m["papel"] in ("degenerada", "chave") or num.get(m["coluna"], 0) >= 80 else "descricao")
        else:
            m.pop("grupo", None)
            m.pop("parte", None)
    rotular(mapa)
    return mapa


def rotular(mapa: list[dict]) -> None:
    """Rótulo = nome da dimensão; o código ganha '(código)' quando a dimensão também tem descrição."""
    desc = {}
    for m in mapa:
        if m.get("grupo") and m.get("parte") == "descricao":
            desc[m["grupo"]] = desc.get(m["grupo"], 0) + 1
    for m in mapa:
        g = m.get("grupo")
        if not g or m["papel"] in ("medida", "ignorar"):
            continue
        if m["papel"] == "tempo":
            m["label"] = m.get("label") or g
        elif m["parte"] == "codigo":
            m["label"] = g + (" (código)" if desc.get(g) else "")
        else:
            m["label"] = g if desc.get(g, 0) <= 1 else f"{g} — {m['coluna']}"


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
    return agrupar(proposta, perfis)
