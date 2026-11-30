"""Orientações semânticas estruturadas para modelagem de finanças públicas.

Não é extração de definições dos PDFs. A classificação por nome de campo
é hipótese técnica e não comprova o significado real do dado. É exibida
separadamente de evidências normativas e exige validação do usuário.
"""

from __future__ import annotations

import re
import unicodedata

_IDENTIFIER = {"id", "num", "numero", "nro", "nr", "cod", "codigo", "chave"}
_AMOUNT = {"valor", "vl", "vlr", "montante", "total"}
_DATE = {"data", "dt"}
_STATUS = {"situacao", "status", "estado"}
_CONCEPTS = (
    ("capag", ("capag", "capacidade pagamento"),
     "Indicador ou classificação fiscal: verificar metodologia, indicadores e vigência antes de calcular."),
    ("empenho", ("empenh",),
     "Etapa de execução da despesa: verificar unidade da transação e possíveis anulações ou reforços."),
    ("liquidacao", ("liquid",),
     "Etapa de execução da despesa: conferir vínculo com o empenho e possibilidade de parcelas."),
    ("pagamento", ("pagamento", "pago", "paga"),
     "Etapa de execução financeira: conferir vínculo com liquidações e pagamentos parciais."),
    ("despesa", ("despesa",),
     "Categoria de valores ou registros de despesa; não pressupor uma única granularidade."),
    ("receita", ("receita", "arrecad",),
     "Categoria de ingresso orçamentário: distinguir previsão, lançamento e arrecadação."),
    ("rreo", ("rreo",),
     "Demonstrativo fiscal: distinguir valores do período e valores acumulados."),
    ("rgf", ("rgf",),
     "Demonstrativo fiscal: confirmar período, abrangência e estrutura de referência."),
)


def normalize(value):
    s = re.sub(r"([a-z\d])([A-Z])", r"\1 \2", str(value or ""))
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", s)).strip()


def classify_field(name):
    """Devolve hipótese de papel dimensional/medida sem executar modelagem."""
    normalized = normalize(name)
    tokens = set(normalized.split())
    concept = next((key for key, aliases, _ in _CONCEPTS
                    if any(a in normalized for a in aliases)), None)
    note = next((tip for key, _, tip in _CONCEPTS if key == concept), "")
    identifier = bool(tokens & _IDENTIFIER or re.search(r"\b(id|num|nr|cod)\d*\b", normalized))
    amount = bool(tokens & _AMOUNT)
    dated = bool(tokens & _DATE)
    status = bool(tokens & _STATUS)
    role = "indefinido"
    aggregation = "não determinada"
    recommendation = "Verificar o dicionário de dados e o grão da fonte antes de classificar."
    relationships = []

    if concept == "capag":
        role = "indicador_composto_candidato"
        recommendation = ("CAPAG exige metodologia normativa válida e indicadores componentes; "
                          "não calcular nem classificar apenas pelo nome da coluna.")
    elif identifier:
        role = "identificador_transacional_candidato"
        aggregation = "não somar"
        recommendation = ("Tratar como identificador, não como medida aditiva. "
                          "Avaliar dimensão degenerada na tabela fato ou vínculo à dimensão "
                          "da transação, conforme o grão real dos dados.")
        if concept == "empenho":
            relationships = ["Um empenho pode aparecer em vários registros de "
                             "liquidação, pagamento, reforço ou anulação; verificar chaves."]
        elif concept == "liquidacao":
            relationships = ["Relacionar à identificação do empenho de origem, se disponível."]
    elif dated:
        role = "data_dimensional_candidata"
        aggregation = "não somar"
        recommendation = ("Sugerir dimensão de tempo; diferenciar data do empenho, "
                          "da liquidação e do pagamento.")
    elif amount:
        role = "medida_monetaria_candidata"
        aggregation = "soma depende do grão e do significado"
        recommendation = ("Candidata a medida monetária. Verificar se o valor é fluxo, saldo "
                          "ou acumulado por período antes de aplicar SUM; evitar dupla contagem.")
    elif status:
        role = "atributo_dimensional_candidato"
        aggregation = "não somar"
        recommendation = "Usar como atributo categórico, sujeito a validação do domínio."
    elif concept:
        role = "conceito_de_negocio_candidato"
        recommendation = ("Nome associado a conceito fiscal, mas papel dimensional ou de "
                          "medida depende do conteúdo e do grão da fonte.")

    return {
        "field": str(name),
        "concept": concept,
        "role_suggestion": role,
        "aggregation": aggregation,
        "recommendation": recommendation,
        "relationships_to_check": relationships,
        "domain_note": note,
        "source": "heurística técnica de nome de campo — não extraída dos PDFs",
        "status": "hipotese_nao_validada",
        "requires_review": True,
    }
