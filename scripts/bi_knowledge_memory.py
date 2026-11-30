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
        "project_id": project_id, "pdfs_available": len(docs),
        "indexed_documents": len(complete), "pending_documents": len(pending),
        "without_text": len(empty),
        "indexed_pages": sum(indexed[x["id"]]["stats"].get("pages_with_text", 0)
                             for x in complete),
        "status": "ready" if complete else "empty",
        "note": ("Memória documental local do projeto. A Modelagem recupera "
                 "trechos dos PDFs com fonte e página; não é treinamento de IA."),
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
