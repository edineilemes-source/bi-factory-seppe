"""Memória documental persistente por projeto para Modelagem (RAG local).

Os PDFs continuam privados em storage/working/projects/<id>; o índice já
existente document_index.json é a fonte da recuperação. Não modifica os
pesos de nenhum LLM, não envia documentos a serviços externos e não aprova
automaticamente regras contábeis ou validade jurídica das fontes.
"""
from __future__ import annotations

import re
import unicodedata

import bi_factory_projects as projects
import bi_knowledge_library as library

MAX_PER_RUN = 30
MAX_TERMS = 30
MAX_EVIDENCE_PER_TERM = 3

# Alias servem somente para procurar EVIDÊNCIAS, não para produzir definições.
# A definição deve ser retirada do PDF, com página e referência verificáveis.
ALIASES = (
    (r"\bcapag\b|capacidade\s+(?:de\s+)?pagamento", "capag"),
    (r"\bempenh\w*|\bempenho\b", "empenho"),
    (r"\bliquid\w*", "liquidacao"),
    (r"\bpoupanca\s+corrente\b", "poupanca corrente"),
    (r"\bendivid\w*|\bdivida\s+consolidada\b", "endividamento"),
    (r"\bliquidez\b", "liquidez relativa"),
    (r"\bdespes\w*", "despesa orcamentaria"),
    (r"\breceit\w*", "receita orcamentaria"),
    (r"\brreo\b", "rreo"),
    (r"\brgf\b", "rgf"),
    (r"\bdca\b", "dca"),
    (r"\bpcasp\b", "pcasp"),
    (r"\bbalanco\s+patrimonial\b", "balanco patrimonial"),
    (r"\bpag\w*|\bpagamento\b", "pagamento"),
)


def _normalized(value):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(value))
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text)).strip()


def _active_pdfs(project_id):
    docs = library.list_library(project_id)["documents"]
    return [d for d in docs if d.get("type") == "document"
            and not d.get("deleted_at") and d.get("file_available")
            and d.get("sha256")]


def memory_status(project_id):
    """Retorna exatamente quais arquivos têm texto registrado na memória."""
    projects.get(project_id)
    docs = _active_pdfs(project_id)
    index = projects._read(library._index_path(project_id),
                           {"version": library.INDEX_VERSION, "documents": {}})
    if index.get("version") != library.INDEX_VERSION:
        raise ValueError("Versão do índice documental incompatível")
    indexed = index.get("documents", {})
    if not isinstance(indexed, dict):
        raise ValueError("Índice documental inválido")
    complete, empty, pending = [], [], []
    for doc in docs:
        entry = indexed.get(doc["id"])
        if not isinstance(entry, dict) or entry.get("sha256") != doc["sha256"]:
            pending.append(doc)
        elif not entry.get("stats", {}).get("pages_with_text", 0):
            empty.append(doc)
        else:
            complete.append(doc)
    return {
        "project_id": project_id, "pdfs_available": len(docs), "documents_available": len(docs),
        "indexed_documents": len(complete), "pending_documents": len(pending),
        "without_text": len(empty),
        "indexed_pages": sum(indexed[x["id"]]["stats"].get("pages_with_text", 0)
                             for x in complete),
        "status": "ready" if complete else "empty",
        "note": ("Memória documental local do projeto. A Modelagem recupera "
                 "trechos dos documentos com fonte e página/segmento; não é treinamento de IA."),
    }


def index_project(payload):
    """Ação explícita: ler PDFs já guardados, manter o índice entre sessões.

    Reaproveita read_selected (hash SHA-256, verificação de acesso ao projeto,
    validação e persistência existentes). Continua após falha individual.
    """
    if not isinstance(payload, dict):
        raise ValueError("Solicitação de memória documental inválida")
    pid = payload.get("project_id")
    projects.get(pid)
    maximum = payload.get("max_files", MAX_PER_RUN)
    if type(maximum) != int or not 1 <= maximum <= MAX_PER_RUN:
        raise ValueError("Limite de PDFs inválido (1 a 30)")
    force = payload.get("force", False)
    if type(force) != bool:
        raise ValueError("Opção de releitura inválida")
    before = memory_status(pid)
    existing = projects._read(library._index_path(pid),
                              {"version": library.INDEX_VERSION, "documents": {}})
    entries = existing.get("documents", {})
    docs = _active_pdfs(pid)
    processed, skipped, failed = [], [], []
    for doc in docs:
        indexed = entries.get(doc["id"], {})
        if (not force and isinstance(indexed, dict)
                and indexed.get("sha256") == doc.get("sha256")):
            skipped.append(doc["title"])
            continue
        if len(processed) + len(failed) >= maximum:
            break
        try:
            response = library.read_selected({"project_id": pid,
                                              "document_ids": [doc["id"]]})
            item = response["read"][0]
            processed.append({"document_id": doc["id"], "title": doc["title"],
                              "status": item["status"],
                              "pages_with_text": item["stats"]["pages_with_text"],
                              "page_count": item["stats"]["page_count"],
                              "truncated": item["stats"]["truncated"]})
        except (ValueError, OSError, RuntimeError, KeyError) as exc:
            failed.append({"title": doc["title"], "error": str(exc)[:180]})
    after = memory_status(pid)
    return {
        **after, "newly_processed": processed, "already_processed": len(skipped),
        "failed": failed, "remaining": after["pending_documents"],
        "note": ("Leitura persistida no contexto do projeto; dados e PDF originais "
                 "preservados. PDFs digitalizados sem texto requerem OCR. "
                 "Fórmulas e vigência normativa exigem validação humana."),
        "previous_indexed": before["indexed_documents"],
    }


def _queries(term):
    normalized = _normalized(term)
    if not normalized:
        return []
    terms = []
    for pattern, canonical in ALIASES:
        if re.search(pattern, normalized):
            terms.append(canonical)
    # A busca literal preserva conceitos não previstos na lista de aliases.
    terms.append(normalized)
    return list(dict.fromkeys(terms))[:4]


def resolve_context(payload):
    """Contexto automático para colunas, medidas e perguntas da Modelagem."""
    if not isinstance(payload, dict):
        raise ValueError("Consulta inválida")
    pid = payload.get("project_id")
    projects.get(pid)
    terms = payload.get("terms", [])
    if not isinstance(terms, list) or len(terms) > MAX_TERMS:
        raise ValueError("Informe até 30 campos ou conceitos")
    result = []
    for term in terms:
        if not isinstance(term, str) or len(term) > 160:
            raise ValueError("Nome de coluna ou conceito inválido")
        variants = _queries(term)
        matches = []
        seen = set()
        for variant in variants:
            if not variant or len(variant) > 160:
                continue
            evidence = library.query_concepts(pid, variant, limit=MAX_EVIDENCE_PER_TERM)
            for hit in evidence["matches"]:
                key = (hit["document_id"], hit["page"], hit["excerpt"][:90])
                if key in seen:
                    continue
                seen.add(key)
                matches.append(hit)
                if len(matches) >= MAX_EVIDENCE_PER_TERM:
                    break
            if len(matches) >= MAX_EVIDENCE_PER_TERM:
                break
        result.append({
            "field": term, "search_terms": variants,
            "matches": matches, "has_context": bool(matches),
            "status": ("evidência localizada; interpretação não homologada"
                       if matches else "sem evidência documental suficiente"),
        })
    status = memory_status(pid)
    return {
        "project_id": pid, "terms": result,
        "indexed_documents": status["indexed_documents"],
        "indexed_pages": status["indexed_pages"],
        "review_required": True,
        "note": ("Trechos localizados em PDFs ativos do projeto. Fonte, página e "
                 "SHA-256 acompanham as evidências; sem fórmula presumida."),
    }


QUESTION_PREFIXES=(
    r"^(?:o que e|oque e|o que significa|qual e o significado de|"
    r"qual o significado de|qual e o conceito de|qual o conceito de|"
    r"defina|explique|me explique|fale sobre|"
    r"como funciona|como se calcula|quais sao os criterios de|"
    r"quais sao os indicadores de|o que sao)\s+",
)
QUESTION_STOPWORDS={"o","a","os","as","um","uma","que","qual","quais","como",
                    "de","da","do","das","dos","e","em","no","na","nos","nas",
                    "para","por","sobre","com","se","ser","sao","isso","esse",
                    "essa","mais","me","diga","voce","pode","explicar","conceito"}

def _focus_question(question):
    """Pesquisa o assunto real, não palavras vazias como 'o que é'."""
    normalized=_normalized(question)
    focused=normalized
    for pattern in QUESTION_PREFIXES:
        focused=re.sub(pattern,"",focused,count=1)
    focused=re.sub(r"^(?:um|uma|a|o|da|de|do)\s+","",focused)
    if not focused:
        focused=normalized
    tokens=[x for x in focused.split() if x not in QUESTION_STOPWORDS]
    # Para perguntas muito longas, mantenha apenas termos informativos.
    return " ".join(tokens[:12]) or focused


def ask_question(payload):
    """Perguntas livres aos PDFs do projeto, somente com evidências rastreáveis.

    Resposta da IA local é opcional e sempre explicitamente identificada.
    Na ausência de modelo, exibe o trecho real do PDF, sem fingir síntese.
    """
    if not isinstance(payload,dict):
        raise ValueError("Pergunta inválida")
    pid=payload.get("project_id")
    projects.get(pid)
    question=payload.get("question")
    if not isinstance(question,str) or not 3<=len(question.strip())<=240:
        raise ValueError("Escreva uma pergunta de 3 a 240 caracteres")
    question=question.strip()
    focus=_focus_question(question)
    suggestion=None
    # A grafia PAPAG é uma troca comum de letra quando se pretende CAPAG.
    # A interface informa explicitamente a aproximação feita.
    if re.search(r"\bpapag\b",focus):
        focus=re.sub(r"\bpapag\b","capag",focus)
        suggestion="PAPAG foi interpretado como CAPAG. Confirme se era esse o termo."
    variants=_queries(focus)
    # Primeiramente procura o conceito exato e seus sinônimos; evita consultas
    # genéricas com 'qual', 'é', 'o que' mascarando resultados irrelevantes.
    concept=variants[0] if variants else focus
    status=memory_status(pid)
    if not status["indexed_documents"]:
        return {"project_id":pid,"question":question,"subject":focus,
                "answer":None,"answer_type":"not_indexed",
                "evidence":[],"suggestion":suggestion,
                "indexed_documents":0,"ai_enabled":False,
                "message":"Ainda não há documentos com texto indexado. Use 'Ler documentos e incorporar conhecimento'.",
                "review_required":True}
    collected=[]
    seen=set()
    for variant in list(dict.fromkeys([concept,focus]+variants)):
        if not variant:
            continue
        matches=library.query_concepts(pid,variant,limit=8)["matches"]
        for item in matches:
            key=(item["document_id"],item["page"],item["excerpt"][:100])
            if key in seen:
                continue
            seen.add(key)
            collected.append(item)
            if len(collected)>=5:
                break
        if len(collected)>=5:
            break
    if not collected:
        return {"project_id":pid,"question":question,"subject":focus,
                "answer":None,"answer_type":"not_found","evidence":[],
                "suggestion":suggestion,
                "indexed_documents":status["indexed_documents"],"ai_enabled":False,
                "message":"Não encontrei trechos suficientes sobre este assunto nos documentos indexados.",
                "review_required":True}
    # A biblioteca já implementa interpretação opcional por Ollama local.
    # O termo focal é usado para impedir que conectivos da pergunta poluam o RAG.
    # BI_FACTORY_RAG_FULL_QUESTION_V1
    generated=library.interpret_for_model({"project_id":pid,"question":question,"search_query":concept})
    ai_text=(generated.get("interpretation") or {}).get("explicacao","")
    answer_type="ai_local" if generated.get("ai_enabled") and ai_text else "excerpt"
    return {"project_id":pid,"question":question,"subject":focus,
            "answer":ai_text if answer_type=="ai_local" else collected[0]["excerpt"],
            "answer_type":answer_type,"evidence":collected,
            "suggestion":suggestion,
            "indexed_documents":status["indexed_documents"],
            "ai_enabled":answer_type=="ai_local",
            "message":("Resposta interpretada pela IA local com base nas evidências."
                       if answer_type=="ai_local" else
                       "Trecho encontrado no PDF. Sem IA local configurada, não há síntese automática."),
            "review_required":True}


# BI-FACTORY-UNIFICADO-20261201: extensão sem sobrescrever funções locais.
import bi_business_semantics as _bi_semantics
_bi_previous_memory_status = memory_status
_bi_previous_index_project = index_project

def memory_status(project_id):
    result = _bi_previous_memory_status(project_id)
    if isinstance(result, dict) and "semantic_catalog" not in result:
        result = {**result, "semantic_catalog": _bi_semantics.list_catalog(project_id)}
    return result

def index_project(payload):
    if isinstance(payload, dict):
        if payload.get("learn_semantics") is True:
            return _bi_semantics.learn_concepts(payload)
        if payload.get("approve_concept"):
            return _bi_semantics.approve_concept({
                "project_id": payload.get("project_id"),
                "concept": payload.get("approve_concept"),
                "confirmed": payload.get("confirmed"),
            })
    return _bi_previous_index_project(payload)


# BI_QUICK_DOCUMENTARY_COMPAT_V2
import bi_business_semantics as business_semantics
def _bi_quick_documentary_ask(payload):
    """Perguntas livres aos PDFs do projeto, somente com evidências rastreáveis.

    Resposta da IA local é opcional e sempre explicitamente identificada.
    Na ausência de modelo, exibe o trecho real do PDF, sem fingir síntese.
    """
    if not isinstance(payload,dict):
        raise ValueError("Pergunta inválida")
    pid=payload.get("project_id")
    projects.get(pid)
    question=payload.get("question")
    if not isinstance(question,str) or not 3<=len(question.strip())<=240:
        raise ValueError("Escreva uma pergunta de 3 a 240 caracteres")
    mode=payload.get("mode","interpret")
    if mode not in ("documentary","interpret"):
        raise ValueError("Modo de consulta inválido")
    question=question.strip()
    focus=_focus_question(question)
    suggestion=None
    # A grafia PAPAG é uma troca comum de letra quando se pretende CAPAG.
    # A interface informa explicitamente a aproximação feita.
    if re.search(r"\bpapag\b",focus):
        focus=re.sub(r"\bpapag\b","capag",focus)
        suggestion="PAPAG foi interpretado como CAPAG. Confirme se era esse o termo."
    variants=_queries(focus)
    # Primeiramente procura o conceito exato e seus sinônimos; evita consultas
    # genéricas com 'qual', 'é', 'o que' mascarando resultados irrelevantes.
    concept=variants[0] if variants else focus
    # Conceitos já aprovados são reutilizados antes da pesquisa por termos.
    # A definição só permanece ativa enquanto documentos e hashes coincidirem.
    approved=None
    for candidate in [business_semantics.classify_field(focus)["concept"],*_queries(focus)]:
        approved=business_semantics.get_approved(pid,candidate)
        if approved:break
    if approved:
        return {"project_id":pid,"question":question,"subject":focus,"mode":mode,
                "answer":approved["definition"],
                "answer_type":"approved_concept",
                "evidence":approved["evidence"],"suggestion":suggestion,
                "indexed_documents":memory_status(pid)["indexed_documents"],
                "ai_enabled":False,
                "message":"Definição do dicionário semântico aprovada para este projeto.",
                "review_required":False}
    status=memory_status(pid)
    if not status["indexed_documents"]:
        return {"project_id":pid,"question":question,"subject":focus,"mode":mode,
                "answer":None,"answer_type":"not_indexed",
                "evidence":[],"suggestion":suggestion,
                "indexed_documents":0,"ai_enabled":False,
                "message":"Ainda não há documentos com texto indexado. Use 'Ler documentos e incorporar conhecimento'.",
                "review_required":True}
    collected=[]
    seen=set()
    for variant in list(dict.fromkeys([concept,focus]+variants)):
        if not variant:
            continue
        matches=library.query_concepts(pid,variant,limit=8)["matches"]
        for item in matches:
            key=(item["document_id"],item["page"],item["excerpt"][:100])
            if key in seen:
                continue
            seen.add(key)
            collected.append(item)
            if len(collected)>=5:
                break
        if len(collected)>=5:
            break
    if not collected:
        return {"project_id":pid,"question":question,"subject":focus,"mode":mode,
                "answer":None,"answer_type":"not_found","evidence":[],
                "suggestion":suggestion,
                "indexed_documents":status["indexed_documents"],"ai_enabled":False,
                "message":"Não encontrei trechos suficientes sobre este assunto nos documentos indexados.",
                "review_required":True}
    # A biblioteca já implementa interpretação opcional por Ollama local.
    # O termo focal é usado para impedir que conectivos da pergunta poluam o RAG.
    if mode=="documentary":
        return {"project_id":pid,"question":question,"subject":focus,"mode":mode,
                "answer":collected[0]["excerpt"],"answer_type":"excerpt",
                "evidence":collected,"suggestion":suggestion,
                "indexed_documents":status["indexed_documents"],"ai_enabled":False,
                "message":"Consulta documental rápida: trechos literais, sem geração pela IA.",
                "review_required":True}
    raise ValueError('Modo documental inválido')

_bi_quick_previous_ask = ask_question
def ask_question(payload):
    if not isinstance(payload,dict):
        return _bi_quick_previous_ask(payload)
    mode=payload.get('mode','interpret')
    if mode not in ('documentary','interpret'):
        raise ValueError('Modo de consulta inválido')
    if mode=='documentary':
        return _bi_quick_documentary_ask(payload)
    return _bi_quick_previous_ask(payload)


# BI_QUICK_CONTEXT_COMPAT_V4
import bi_business_semantics as _bi_quick_semantics
_bi_quick_previous_context = resolve_context
def resolve_context(payload):
    original = _bi_quick_previous_context(payload)
    if not isinstance(original, dict) or not isinstance(original.get("terms"), list):
        raise ValueError("Formato local do contexto desconhecido")
    result = dict(original)
    rows = []
    for row in original["terms"]:
        if not isinstance(row,dict) or not isinstance(row.get("field"),str):
            raise ValueError("Campo do contexto local desconhecido")
        item = dict(row)
        if "semantic_suggestion" not in item:
            item["semantic_suggestion"] = _bi_quick_semantics.classify_field(item["field"])
        if "business_concept" not in item:
            item["business_concept"] = _bi_quick_semantics.get_approved(payload["project_id"],item["semantic_suggestion"].get("concept"))
        rows.append(item)
    result["terms"] = rows
    result["review_required"] = True
    return result


# Documentary-only public entry point; legacy implementations remain available in Git.
def ask_question(payload):
    if not isinstance(payload, dict):
        raise ValueError("Pergunta inválida")
    pid = payload.get("project_id")
    projects.get(pid)
    question = payload.get("question")
    if not isinstance(question, str) or not 3 <= len(question.strip()) <= 240:
        raise ValueError("Escreva uma pergunta de 3 a 240 caracteres")
    if payload.get('mode', 'documentary') not in ('documentary', 'interpret'):
        raise ValueError('Modo de consulta inválido')
    question = question.strip()
    focus = _focus_question(question)
    suggestion = None
    if focus == 'papag':
        focus = 'capag'
        suggestion = 'PAPAG foi interpretado como CAPAG. Confirme o termo.'
    status = memory_status(pid)
    evidence = library.query_document_text(pid, focus, document_id=payload.get("document_id"))
    return {"project_id": pid, "question": question, "subject": focus,
            "mode": "documentary", "suggestion": suggestion, "ai_enabled": False, "review_required": True,
            "indexed_documents": status["indexed_documents"], "evidence": evidence,
            "answer": evidence[0]["excerpt"] if evidence else None,
            "answer_type": "excerpt" if evidence else ("not_found" if status["indexed_documents"] else "not_indexed"),
            "message": "Trechos originais encontrados." if evidence else "Nenhum trecho localizado. Confira a indexação ou tente outras palavras."}
