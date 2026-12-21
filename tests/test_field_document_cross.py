"""Cruzamento campo da planilha × texto dos documentos lidos do projeto.

Sem IA e sem valores de linhas: só o nome do campo vira consulta ao índice
documental. Texto sintético; nenhum documento real.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bi_domain_field_semantics as sem  # noqa: E402
import bi_factory_projects as projects  # noqa: E402
import bi_knowledge_library as library  # noqa: E402

TEXTO = ("Seção 3. O empenho é o ato emanado de autoridade competente que cria para o Estado "
         "obrigação de pagamento pendente ou não de implemento de condição. "
         "A liquidação consiste na verificação do direito adquirido pelo credor. "
         "A unidade gestora é a unidade orçamentária ou administrativa investida do poder de gerir recursos.")


@pytest.fixture()
def projeto(tmp_path, monkeypatch):
    monkeypatch.setattr(projects, "DIR", tmp_path)
    monkeypatch.setattr(projects, "REGISTRY", tmp_path / "projects.json")
    pid = projects.LEGACY_ID
    raw = b"%PDF-1.4\n1 0 obj\n<</Type/Catalog>>\nendobj\n%%EOF"
    sha = hashlib.sha256(raw).hexdigest()
    doc = {"id": str(uuid4()), "type": "document", "title": "Manual de teste", "sha256": sha,
           "filename": sha + ".pdf", "status": "PDF original armazenado"}
    (tmp_path / pid / "originals").mkdir(parents=True)
    (tmp_path / pid / "originals" / (sha + ".pdf")).write_bytes(raw)
    projects._write(tmp_path / pid / "knowledge.json", [doc])
    library.read_selected({"project_id": pid, "document_ids": [doc["id"]]},
                          lambda _raw: ([{"page": 12, "text": TEXTO}],
                                        {"page_count": 12, "pages_processed": 12, "pages_with_text": 1}))
    return pid, doc


def campo(nome):
    return {"original_name": nome, "sheet": "Sheet1", "technical_name": nome}


def test_termos_de_busca_do_nome_do_campo():
    termos, nucleo = sem.doc_terms("Número Empenho")
    assert nucleo == ["empenho"], "número é genérico quando há termo de negócio"
    termos, _ = sem.doc_terms("Empenhado")
    assert "empenho" in termos, "flexão simples: empenhado → empenho"
    termos, _ = sem.doc_terms("Vl Liq")
    assert "liquidacao" in termos, "abreviação expandida"


def test_campo_encontra_trecho_e_definicao(projeto):
    pid, doc = projeto
    hits = sem.document_hits(pid, campo("Número Empenho"))
    assert hits and hits[0]["document_id"] == doc["id"] and hits[0]["page"] == 12
    assert hits[0]["suggestion"].startswith("O empenho é o ato emanado")
    gestora = sem.document_hits(pid, campo("Código Unidade Gestora"))
    assert "unidade gestora" in gestora[0]["suggestion"].lower()
    assert sem.document_hits(pid, campo("Contrato_Mestre")) == []
    assert sem.library_status(pid) == {"documents": 1, "read": 1}


def test_definicao_exige_verbo_de_definicao_perto_do_termo():
    assert sem.definition("Os valores do empenho foram somados.", ["empenho"]) == ""
    assert sem.definition("A liquidação consiste na verificação do direito.", ["liquidacao"]).startswith("A liquidação")
