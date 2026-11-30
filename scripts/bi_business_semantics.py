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


# Este catálogo é diferente das hipóteses acima: só aceita definições geradas
# por um modelo real, ancoradas em PDFs indexados e aprovadas explicitamente.
# Não existe preenchimento artificial de conceitos quando a IA não está pronta.
CATALOG_VERSION=1
CANONICAL_TERMS=(
    ("empenho","empenho"),
    ("liquidacao","liquidação"),
    ("pagamento","pagamento"),
    ("despesa","despesa orçamentária"),
    ("capag","capag"),
    ("receita","receita orçamentária"),
    ("rreo","rreo"),
    ("rgf","rgf"),
)


def _catalog_path(pid):
    import bi_factory_projects as projects
    projects.get(pid)
    return projects.DIR/pid/"business_concepts.json"


def _data(pid):
    import bi_factory_projects as projects
    record=projects._read(_catalog_path(pid),
                          {"version":CATALOG_VERSION,"concepts":{}})
    if record.get("version")!=CATALOG_VERSION or not isinstance(record.get("concepts"),dict):
        raise ValueError("Versão do dicionário semântico não suportada")
    return record


def _valid_sources(pid,entry):
    """Ignora definições cujas fontes foram excluídas ou substituídas."""
    import bi_knowledge_library as library
    indexed=library.list_library(pid)["documents"]
    active={doc["id"]:doc for doc in indexed
            if doc.get("type")=="document" and not doc.get("deleted_at")
            and doc.get("file_available")}
    refs=entry.get("evidence",[])
    return bool(refs) and all(
        hit.get("document_id") in active and
        hit.get("sha256")==active[hit["document_id"]].get("sha256") and
        isinstance(hit.get("page"),int) and hit["page"]>0
        for hit in refs
    )


def list_catalog(pid):
    saved=_data(pid)["concepts"]
    concepts=[]
    for key,row in sorted(saved.items()):
        valid=_valid_sources(pid,row)
        concepts.append({**row,"concept":key,
                         "source_current":valid,
                         "usable_for_modeling":valid and row.get("status")=="approved"})
    return {"project_id":pid,"concepts":concepts,
            "approved":sum(bool(x["usable_for_modeling"]) for x in concepts),
            "drafts":sum(x.get("status")=="draft" for x in concepts),
            "model_required":True,
            "message":"Somente conceitos gerados por IA e aprovados com fonte válida são reutilizados."}


def get_approved(pid,concept):
    if not concept:
        return None
    key=normalize(concept).replace(" ","_")
    saved=_data(pid)["concepts"]
    row=saved.get(key)
    if row and row.get("status")=="approved" and _valid_sources(pid,row):
        return {**row,"concept":key}
    return None


def learn_concepts(payload):
    """Extrai explicações por IA local; salva apenas RASCUNHOS rastreáveis."""
    from datetime import datetime,timezone
    import bi_factory_projects as projects
    import bi_knowledge_library as library
    import os

    if not isinstance(payload,dict):
        raise ValueError("Parâmetros de aprendizagem inválidos")
    pid=payload.get("project_id")
    projects.get(pid)
    count=payload.get("max_concepts",3)
    if type(count)!=int or not 1<=count<=4:
        raise ValueError("Processar de 1 a 4 conceitos por lote")
    if not os.environ.get("BI_KNOWLEDGE_OLLAMA_MODEL","").strip():
        return {"project_id":pid,"status":"model_not_configured",
                "created":[],"failed":[],
                "message":"Não há IA local configurada. O sistema não fingirá ter aprendido os PDFs.",
                "catalog":list_catalog(pid)}
    saved=_data(pid)
    pending=[(key,term) for key,term in CANONICAL_TERMS
             if key not in saved["concepts"] or
             not (_valid_sources(pid,saved["concepts"][key]) and
                  saved["concepts"][key].get("status") in ("approved","draft"))]
    created,failed=[],[]
    for key,term in pending[:count]:
        answer=library.interpret_for_model({"project_id":pid,"question":term})
        interpretation=answer.get("interpretation") or {}
        explanation=interpretation.get("explicacao")
        citations=interpretation.get("referencias",[])
        evidence=answer.get("evidence",[])
        chosen=[]
        for ref in citations if isinstance(citations,list) else []:
            try:
                item=evidence[int(ref)-1]
                if item not in chosen:chosen.append(item)
            except (ValueError,TypeError,IndexError):
                continue
        if not answer.get("ai_enabled") or not isinstance(explanation,str) or len(explanation.strip())<20 or not chosen:
            failed.append({"concept":key,"reason":answer.get("status","Fontes não suficientes")})
            continue
        # Não aceitar evidências de documentos alterados/excluídos durante a geração.
        candidate={"concept":key,"title":term,
                   "definition":explanation.strip()[:2000],
                   "kind":str(interpretation.get("tipo_sugerido","indefinido"))[:40],
                   "formula_unapproved":str(interpretation.get("formula_sugerida",""))[:500],
                   "gaps":str(interpretation.get("lacunas",""))[:600],
                   "evidence":[{k:v for k,v in hit.items()
                       if k in ("document_id","sha256","page","title","source_url",
                                 "validity_note","excerpt")} for hit in chosen[:5]],
                   "status":"draft","engine":"ollama_local",
                   "created_at":datetime.now(timezone.utc).isoformat()}
        if not _valid_sources(pid,candidate):
            failed.append({"concept":key,"reason":"Fonte mudou ou foi excluída"})
            continue
        saved["concepts"][key]=candidate
        created.append(key)
    if created:
        with projects.LOCK:
            # Não sobrescrever aprovações concorrentes.
            latest=_data(pid)
            for key in created:
                if latest["concepts"].get(key,{}).get("status")!="approved":
                    latest["concepts"][key]=saved["concepts"][key]
            projects._write(_catalog_path(pid),latest)
    return {"project_id":pid,"status":"drafts_generated" if created else "no_new_drafts",
            "created":created,"failed":failed,"catalog":list_catalog(pid),
            "message":"Rascunhos criados com IA e fontes. Aprovação humana obrigatória."}


def approve_concept(payload):
    """Aprovação explícita. É feita por um usuário da aplicação, não pela IA."""
    from datetime import datetime,timezone
    import bi_factory_projects as projects

    if not isinstance(payload,dict) or payload.get("confirmed") is not True:
        raise ValueError("Aprovação explícita é obrigatória")
    pid=payload.get("project_id")
    key=normalize(payload.get("concept","")).replace(" ","_")
    if key not in dict(CANONICAL_TERMS):
        raise ValueError("Conceito não reconhecido")
    with projects.LOCK:
        saved=_data(pid)
        row=saved["concepts"].get(key)
        if not row or row.get("status")!="draft":
            raise ValueError("É necessário um rascunho antes da aprovação")
        if not _valid_sources(pid,row):
            raise ValueError("Fontes ausentes ou modificadas: impossível aprovar")
        row["status"]="approved"
        row["approved_at"]=datetime.now(timezone.utc).isoformat()
        projects._write(_catalog_path(pid),saved)
    return {"project_id":pid,"concept":key,"approved":True,
            "catalog":list_catalog(pid)}
