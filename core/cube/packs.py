"""Pacotes de domínio do cubo.

O núcleo do cubo é genérico: perfila colunas e propõe papéis (dimensão,
medida, chave, degenerada) sem saber do assunto. Um pacote de domínio só
acrescenta conhecimento específico: nomes de conceitos, padrões de valores,
hierarquias derivadas e medidas calculadas. Contabilidade pública é o
primeiro pacote; folha de pagamento e contratos entram como novos pacotes
sem mudar o núcleo.

Todo conceito sugerido por um pacote continua sendo proposta: a publicação
do cubo exige aprovação explícita.
"""
from __future__ import annotations

import re
import unicodedata

CATEGORIA = {"3": "Despesas Correntes", "4": "Despesas de Capital", "9": "Reserva de Contingência"}
GRUPO = {"1": "Pessoal e Encargos Sociais", "2": "Juros e Encargos da Dívida", "3": "Outras Despesas Correntes",
         "4": "Investimentos", "5": "Inversões Financeiras", "6": "Amortização da Dívida",
         "9": "Reserva de Contingência"}
MODALIDADE = {"20": "Transferências à União", "30": "Transferências a Estados e ao DF",
              "31": "Transferências a Estados e DF - Fundo a Fundo", "40": "Transferências a Municípios",
              "41": "Transferências a Municípios - Fundo a Fundo",
              "50": "Transferências a Instituições Privadas sem Fins Lucrativos",
              "60": "Transferências a Instituições Privadas com Fins Lucrativos",
              "70": "Transferências a Instituições Multigovernamentais",
              "71": "Transferências a Consórcios Públicos", "80": "Transferências ao Exterior",
              "90": "Aplicações Diretas", "91": "Aplicação Direta - Operações Intraorçamentárias",
              "93": "Aplicação Direta - Op. entre Órgãos, Fundos e Entidades", "99": "A Definir"}


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text).lower())
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


def _digits(v: str) -> str:
    return re.sub(r"\D", "", str(v))


def _grupo_fonte(f: str) -> str:
    n = norm(f)
    for chave, rot in (("sus", "Saúde (SUS)"), ("saude", "Saúde (SUS)"), ("fundeb", "Educação (FUNDEB)"),
                       ("ensino", "Educação (MDE)"), ("educa", "Educação (outras)"),
                       ("assist", "Assistência social"), ("nao vinculad", "Recursos livres (impostos)"),
                       ("conv", "Convênios"), ("opera", "Operações de crédito"), ("previd", "Previdência")):
        if chave in n:
            return rot
    return "Outras vinculações"


# Cada conceito: id, rótulo, papel, sinônimos de nome de coluna, padrão de valores.
CONTABILIDADE_PUBLICA = {
    "id": "contabilidade_publica",
    "nome": "Contabilidade pública (MCASP/MDF)",
    "conceitos": [
        {"id": "exercicio", "nome": "Exercício", "papel": "dimensao", "sinonimos": ["ano", "exercicio"], "padrao": r"^(19|20)\d{2}$"},
        {"id": "data_movimento", "nome": "Data do movimento", "papel": "tempo", "sinonimos": ["data", "data empenho", "data movimento", "dt empenho"], "padrao": r"^\d{2}/\d{2}/\d{4}$|^\d{4}-\d{2}-\d{2}"},
        {"id": "orgao", "nome": "Órgão", "papel": "dimensao", "sinonimos": ["orgao", "secretaria", "orgao superior"]},
        {"id": "unidade_gestora_codigo", "nome": "Código da UG", "papel": "degenerada", "sinonimos": ["uge", "ug", "cod ug", "codigo ug", "codigo unidade gestora", "cod unidade gestora"]},
        {"id": "unidade_gestora", "nome": "Unidade gestora", "papel": "dimensao", "sinonimos": ["unidade", "unidade orcamentaria", "unidade gestora"]},
        {"id": "fonte_recurso", "nome": "Fonte de recursos", "papel": "dimensao", "sinonimos": ["fonte", "fonte recurso", "fonte de recursos", "destinacao"]},
        {"id": "natureza_despesa", "nome": "Natureza da despesa", "papel": "dimensao", "sinonimos": ["natureza", "natureza despesa", "categoria", "nd"], "padrao": r"^[349]\.?[1-9]\.?\d{2}\.?\d{2}(\.?\d{2})?$"},
        {"id": "elemento_despesa", "nome": "Elemento de despesa", "papel": "dimensao", "sinonimos": ["elemento", "elemento despesa"]},
        {"id": "subelemento", "nome": "Subelemento", "papel": "dimensao", "sinonimos": ["item", "subelemento", "item classificacao despesa"], "padrao": r"^\d{2}\s*-\s*.+"},
        {"id": "credor", "nome": "Credor", "papel": "dimensao", "sinonimos": ["fornecedor", "credor", "favorecido", "beneficiario"]},
        {"id": "documento_credor", "nome": "CPF/CNPJ do credor", "papel": "chave", "sinonimos": ["cnpj", "cpf", "cpf cnpj", "documento"]},
        {"id": "contrato_empenho", "nome": "Contrato", "papel": "degenerada", "sinonimos": ["contrato", "contrato mestre", "numero contrato", "contrato empenho"]},
        {"id": "numero_empenho", "nome": "Número do empenho", "papel": "degenerada", "sinonimos": ["empenho", "numero empenho", "nota empenho", "ne", "numero nota empenho"]},
        {"id": "processo_licitatorio", "nome": "Processo licitatório", "papel": "degenerada", "sinonimos": ["processo", "processo licitatorio"]},
        {"id": "modalidade_licitacao", "nome": "Modalidade de licitação", "papel": "dimensao", "sinonimos": ["modalidade", "modalidade licitacao", "modalidade da licitacao"]},
        {"id": "valor_empenhado", "nome": "Empenhado", "papel": "medida", "sinonimos": ["empenhado", "total empenhado", "valor empenhado", "vl empenhado"]},
        {"id": "valor_liquidado", "nome": "Liquidado", "papel": "medida", "sinonimos": ["liquidado", "total liquidado", "valor liquidado", "vl liquidado"]},
        {"id": "valor_pago", "nome": "Pago", "papel": "medida", "sinonimos": ["pago", "total pago", "valor pago", "vl pago"]},
    ],
    "medidas_derivadas": [
        {"key": "a_liquidar", "label": "A liquidar", "agg": "sum_expr", "expr": ["valor_empenhado", "-", "valor_liquidado"]},
        {"key": "a_pagar", "label": "A pagar (liquidado − pago)", "agg": "sum_expr", "expr": ["valor_liquidado", "-", "valor_pago"]},
        {"key": "pct_pago", "label": "% pago", "agg": "ratio", "num": "valor_pago", "den": "valor_empenhado", "format": "percent"},
    ],
}


def derivacoes_contabilidade(conceitos_presentes: set[str]):
    """Colunas derivadas: (chave, rótulo, conceito de origem, função, entra no editor)."""
    out = []
    if "natureza_despesa" in conceitos_presentes:
        out += [
            ("categoria_economica", "Categoria econômica", "natureza_despesa",
             lambda v: CATEGORIA.get(_digits(v)[:1], "Não classificada"), True),
            ("grupo_despesa", "Grupo de despesa", "natureza_despesa",
             lambda v: GRUPO.get(_digits(v)[1:2], "Não classificado"), True),
            ("modalidade_aplicacao", "Modalidade de aplicação", "natureza_despesa",
             lambda v: MODALIDADE.get(_digits(v)[2:4], "Modalidade " + _digits(v)[2:4]), True),
        ]
    if "fonte_recurso" in conceitos_presentes:
        out.append(("grupo_fonte", "Grupo de fonte", "fonte_recurso", _grupo_fonte, True))
    return out


PACKS = {"generico": {"id": "generico", "nome": "Genérico (qualquer assunto)", "conceitos": [], "medidas_derivadas": []},
         "contabilidade_publica": CONTABILIDADE_PUBLICA}
DERIVACOES = {"contabilidade_publica": derivacoes_contabilidade}
HIERARQUIAS = {"contabilidade_publica": [
    {"key": "natureza", "label": "Natureza da despesa",
     "levels": ["categoria_economica", "grupo_despesa", "modalidade_aplicacao", "elemento_despesa", "subelemento"]},
    {"key": "estrutura", "label": "Estrutura organizacional", "levels": ["orgao", "unidade_gestora"]},
    {"key": "fonte", "label": "Fonte de recursos", "levels": ["grupo_fonte", "fonte_recurso"]},
]}


def listar():
    return [{"id": p["id"], "nome": p["nome"], "conceitos": len(p["conceitos"])} for p in PACKS.values()]


def obter(pack_id: str | None) -> dict:
    return PACKS.get(pack_id or "generico") or PACKS["generico"]

