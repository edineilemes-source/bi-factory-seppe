"""React adapter for the original Prepared / Grain / Dimensional / Star engines.
The first pilot is restricted to one sheet with unambiguous column names.
All stages use the server-owned original and domain-scoped semantic decisions.
"""
from pathlib import Path
from dataclasses import dataclass
from threading import Lock
import json

from bi_knowledge_compiler import digest

LOCK=Lock()
MAX_ROWS=50000
MAX_FIELDS=100
MAX_CELLS=1000000

def pilot_guard(report):
    sheets=report.observed_profile.sheets
    if len(sheets)!=1:raise ValueError("Nesta homologação, use uma fonte com uma única aba.")
    sh=sheets[0]
    names=[f.original_name for f in sh.fields]
    if not names or len(set(names))!=len(names) or set(names)&{"source_row_id","sheet_name","source_row_number"}:
        raise ValueError("Cabeçalhos duplicados ou reservados: revise a fonte antes de modelar.")
    if sh.approximate_row_count>MAX_ROWS or len(names)>MAX_FIELDS or sh.approximate_row_count*len(names)>MAX_CELLS:
        raise ValueError("Limite do piloto: 50 mil linhas, 100 campos e 1 milhão de células.")

def source_bytes(analytics,record):
    name=record.report.observed_profile.original_name
    if Path(name).name!=name or "\\" in name or name in (".",".."):raise ValueError("Nome de origem inválido.")
    root=analytics.RAW_DIRECTORY.resolve()
    path=root/record.analysis_id/name
    if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
        raise ValueError("Original não localizado. A análise amostral não substitui o arquivo completo.")
    if path.stat().st_size>analytics.MAX_FILE_BYTES:raise ValueError("Original excede limite de entrada.")
    raw=path.read_bytes()
    if analytics.repository().document_id(raw)[0]!=record.source_document_id:
        raise ValueError("Original alterado: registre uma nova análise.")
    return name,raw

def inputs(pid,aid):
    import bi_knowledge_domains as d
    import bi_factory_analytics_adapter as a
    import bi_domain_field_semantics as fs
    from core.profiling.models import SemanticRole
    from core.semantic.models import ValidationStatus
    p,_,path=d.context(pid)
    reg=d.load(pid);source=d.source_for(reg,aid)
    did=source["domain_id"]
    if d.domain(reg,did).get("provisional"):raise ValueError("Confirme o assunto da fonte antes da modelagem.")
    repo=a.repository()
    record=repo.get_analysis(a._validated_id(aid))
    if record is None:raise ValueError("Análise não encontrada.")
    from bi_structural_model import roles_for
    structural_roles=roles_for(source)
    report=record.report.model_copy(deep=True)
    for sh in report.observed_profile.sheets:
        for field in sh.fields:
            if field.original_name in structural_roles:
                field.semantic_role_candidate=SemanticRole(structural_roles[field.original_name])
                field.is_candidate_key=False
    fields=[{**f.model_dump(mode="json"),"sheet":s.name} for s in report.observed_profile.sheets for f in s.fields]
    evidence=d.records_for(pid,did)
    enriched=fs.enrich(pid,aid,fields,evidence)
    decisions={f["sheet"]+"::"+f["technical_name"]:f["domain_semantics"] for f in enriched if f["domain_semantics"]}
    # Never publish modifications to the legacy semantic catalog; override the
    # copy consumed by this run. Reused historical roles require domain evidence.
    for v in report.validated_semantics:
        decision=decisions.get(v.source_field_id)
        if v.field_name in structural_roles:
            v.original_hypothesis=SemanticRole(structural_roles[v.field_name])
            v.validated_role=None
            v.validation_status=ValidationStatus.UNRESOLVED
        elif decision:
            v.validated_role=SemanticRole(decision["role"])
            v.validation_status=ValidationStatus.USER_CONFIRMED
        elif v.knowledge_reused:
            v.validated_role=None
            v.validation_status=ValidationStatus.UNRESOLVED
    stamp=digest(json.dumps({"report":record.report.model_dump(mode="json"),"decisions":decisions,
                            "domain":did,"version":"domain-pipeline-v2" if structural_roles else "domain-pipeline-v1","structure":source.get("structural_token") if structural_roles else None},sort_keys=True,ensure_ascii=False))
    return p,a,repo,record,report,path.parent/"domain-pipeline"/did/(aid+".json"),stamp,decisions

def reader_for(artifact):
    from core.prepared.artifact_reader import PreparedDatasetArtifactReader
    return PreparedDatasetArtifactReader(artifact,analysis_id=artifact.analysis_id,
        prepared_dataset_id=artifact.prepared_dataset_id,source_document_id=artifact.source_document_id,
        version=artifact.version,fingerprint=artifact.fingerprint)

@dataclass
class ArtifactDataset:
    """Same structural interface as the original artifact-backed modeling UI."""
    artifact: object
    reader: object
    unresolved_quality_issues: list
    def __getattr__(self,name):
        return getattr(self.artifact,name)
    @property
    def rows(self):
        return self._rows()
    def _rows(self):
        from core.prepared.models import PreparedRow
        fields={f.source_name:f.source_field_id for f in self.artifact.schema_fields}
        for chunk in self.reader.iter_chunks():
            for row in chunk:
                yield PreparedRow(source_row_id=row["source_row_id"],sheet_name=row["sheet_name"],
                    source_row_number=int(row["source_row_number"]),
                    values={fid:row.get(name) for name,fid in fields.items()})

def public_state(state,stamp):
    if not state:return {"status":"not_started"}
    if state["stamp"]!=stamp:return {"status":"stale","message":"Semântica alterada. Prepare uma nova versão."}
    return {k:v for k,v in state.items() if k not in ("stamp","quality","artifact_id")}

def execute(pid,data,action):
    if not LOCK.acquire(blocking=False):raise ValueError("Outro processamento de modelagem está em andamento.")
    try:return _execute(pid,data,action)
    finally:LOCK.release()

def _execute(pid,data,action):
    from core.ingestion.file_loader import load_tabular_file
    from core.quality.engine import analyze_data_quality
    from core.quality.models import DataQualityReport
    from core.prepared.generation import generate_prepared_dataset_artifact
    from core.grain.artifact_discovery import discover_grain_from_artifact
    from core.grain.models import GrainDiscoveryReport,GrainDefinition
    from core.grain.validation import validate_grain
    from core.dimensional.discovery import discover_dimensions
    from core.dimensional.models import DimensionalDiscoveryReport,ProposalStatus
    from core.dimensional.validation import validate_dimensional_discovery
    from core.star.engine import build_star_schema_contract
    aid=data.get("analysis_id")
    p,a,repo,record,report,path,stamp,decisions=inputs(pid,aid)
    import bi_knowledge_domains as domains
    import bi_structural_model as structural
    source=domains.source_for(domains.load(pid),aid)
    if source.get("structural_parent") and not structural.current(source):
        if action=="pipeline-status":return {"status":"structural_upgrade_required","message":"Fonte normalizada V1. Abra o XLSX original em Entrada de dados e gere a versão V2 para revisar o grão. A versão anterior está preservada."}
        raise ValueError("Atualize a normalização para V2 em Entrada de dados.")
    state=p._read(path,None)
    if action=="pipeline-status":return public_state(state,stamp)
    if action=="prepare":
        name=record.report.observed_profile.original_name
        if name.lower().endswith((".xlsx",".xlsm")):
            from bi_structural_intake import preview
            if preview(pid,{"analysis_id":aid})["status"] in ("candidate","blocked"):
                raise ValueError("Normalize a matriz temporal em Entrada de dados antes de preparar os dados.")
        pilot_guard(report)
        name,raw=source_bytes(a,record)
        sampled=load_tabular_file(name,raw)
        quality=analyze_data_quality(sampled,report)
        # Use bounded-memory original engine; check metadata before discovery.
        artifact=generate_prepared_dataset_artifact(name,raw,report,quality,
            version=repo.next_prepared_version(aid),artifact_root=path.parent/"artifacts",preview_rows=0)
        repo.save_prepared_artifact(artifact)
        state={"stamp":stamp,"artifact_id":artifact.prepared_dataset_id,
            "quality":quality.model_dump(mode="json"),"status":"prepared",
            "prepared":{"id":artifact.prepared_dataset_id,"version":artifact.version,
            "rows":artifact.row_count,"fields":artifact.field_count,"status":artifact.status.value,
            "fingerprint":artifact.fingerprint,"domain_decisions":len(decisions),
                "quality_issue_count":len(quality.issues),"quality_scope":"amostral"}}
    else:
        if not state or state["stamp"]!=stamp:raise ValueError("Prepare uma nova versão com a semântica atual.")
        artifact=repo.get_prepared_artifact(state["artifact_id"])
        if artifact is None or artifact.analysis_id!=aid or artifact.source_document_id!=record.source_document_id:
            raise ValueError("Dataset preparado incompatível.")
        if artifact.status.value=="BLOCKED":raise ValueError("Quality Gate bloqueou a fonte; revise as questões de qualidade.")
        if artifact.row_count>MAX_ROWS or artifact.field_count>MAX_FIELDS or artifact.row_count*artifact.field_count>MAX_CELLS:
            raise ValueError("Dataset excede o limite de homologação.")
        reader=reader_for(artifact)
        quality=DataQualityReport.model_validate(state["quality"])
        dataset=ArtifactDataset(artifact,reader,quality.issues)
        if action=="grain":
            version=repo.next_grain_report_version(artifact.prepared_dataset_id)
            result=structural.grain(reader,source,version) if structural.current(source) else discover_grain_from_artifact(reader,version=version)
            repo.save_grain_discovery_report(result)
            state={k:v for k,v in state.items() if k in ("stamp","artifact_id","quality","prepared")}
            state.update(status="grain_candidate",grain=result.model_dump(mode="json"),
                grain_warning="A descoberta por artefato avalia unicidade/cobertura completas; não comprova todas as dependências ou riscos de agregação.")
        elif action=="confirm-grain":
            if state["status"]!="grain_candidate" or data.get("confirmed") is not True:raise ValueError("Confirme a proposta de grão apresentada.")
            observed=GrainDiscoveryReport.model_validate(state["grain"])
            if data.get("report_id")!=observed.grain_discovery_report_id:raise ValueError("Relatório desatualizado.")
            candidate=next((c for c in observed.grain_candidates if c.candidate_id==data.get("candidate_id")),None)
            # Restrict this pilot to a unique, complete key; other grain types
            # require the richer original review workflow, not automatic approval.
            if observed.grain_classification.value=="MULTI_GRAIN":raise ValueError("Fonte com múltiplos grãos exige revisão específica; não aprovada neste piloto.")
            if not candidate or candidate.distinct_count!=artifact.row_count or candidate.complete_row_count!=artifact.row_count or not artifact.row_count:
                raise ValueError("Selecione candidato com unicidade e cobertura de 100%.")
            description=data.get("description")
            if not isinstance(description,str) or not 1<=len(description.strip())<=300:raise ValueError("Descreva o que uma linha representa.")
            definition=validate_grain(observed,candidate_id=candidate.candidate_id,user_grain_description=description.strip(),
                version=repo.next_grain_definition_version(artifact.prepared_dataset_id))
            repo.save_grain_definition(definition)
            state.update(status="grain_confirmed",grain_definition=definition.model_dump(mode="json"))
        elif action=="dimensional":
            if state["status"]!="grain_confirmed":raise ValueError("Confirme primeiro o grão.")
            grain=GrainDefinition.model_validate(state["grain_definition"])
            observed=GrainDiscoveryReport.model_validate(state["grain"])
            constraints=structural.dimensional_constraints(artifact,source)
            result=discover_dimensions(dataset,grain,observed,identifier_constraints=constraints,version=repo.next_dimensional_report_version(artifact.prepared_dataset_id))
            if structural.current(source):result=structural.refine_dimensional(result,artifact,source)
            repo.save_dimensional_discovery_report(result)
            state.update(status="dimensional_candidate",dimensional=result.model_dump(mode="json"))
        elif action=="star":
            if state["status"]!="dimensional_candidate" or data.get("confirmed") is not True:raise ValueError("Revise e confirme a proposta dimensional.")
            observed=DimensionalDiscoveryReport.model_validate(state["dimensional"])
            if data.get("report_id")!=observed.report_id:raise ValueError("Proposta desatualizada.")
            if observed.unresolved_fields:raise ValueError("Há campos não resolvidos; revise a semântica e prepare uma nova versão.")
            grain=GrainDefinition.model_validate(state["grain_definition"])
            validated=validate_dimensional_discovery(observed,version=repo.next_dimensional_validation_version(artifact.prepared_dataset_id))
            if validated.status!=ProposalStatus.READY_FOR_STAR_SCHEMA:raise ValueError("Descoberta dimensional não está pronta.")
            repo.save_validated_dimensional_discovery(validated)
            star=build_star_schema_contract(dataset,grain,validated,identifier_constraints=structural.dimensional_constraints(artifact,source),version=repo.next_star_schema_report_version(artifact.prepared_dataset_id))
            repo.save_star_schema_contract_report(star)
            state.update(status="star_candidate",star=star.model_dump(mode="json"))
        else:raise ValueError("Etapa inválida.")
    # State is scoped to project/domain/analysis. Reject changed inputs before
    # advancing the pointer; original versions remain in the repository.
    with p.LOCK:
        if inputs(pid,aid)[6]!=stamp:raise ValueError("Semântica mudou durante a execução. Gere nova versão.")
        p._write(path,state)
    return public_state(state,stamp)
