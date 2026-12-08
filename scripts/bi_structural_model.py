"""Structure-aware modeling of confirmed monthly matrices; no invented official keys."""
import csv
import io
import json
import re
import unittest
from collections import Counter,defaultdict
from uuid import uuid4
from bi_knowledge_compiler import digest,key

VERSION="year-month-unpivot-v2"
BASE_FIELDS=["Ano","Mes","Valor","Linha_Origem","Coluna_Origem"]
ITEM="Item_Origem"
LEVEL="Nivel_Registro"
CODE="Codigo_Classificacao"
DESC="Descricao_Classificacao"
LINEAGE=("Linha_Origem","Coluna_Origem")
EXTRA=(ITEM,LEVEL,CODE,DESC)

def enrich_csv(raw,report):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8"),newline=""))
    fields=reader.fieldnames or []
    if fields!=report["fields"] or fields[-5:]!=BASE_FIELDS or len(fields) not in (6,7):
        raise ValueError("Estrutura normalizada incompatível.")
    descriptors=fields[:-5]
    if {key(f) for f in fields}&{key(f) for f in EXTRA}:raise ValueError("Nome de campo reservado para estrutura analítica.")
    rows=list(reader)
    if len(rows)!=report["output_rows"]:raise ValueError("Contagem divergente da normalização.")
    # Split only when the literal value contains an explicit numeric prefix.
    # Do not invent classification codes for group-only records.
    def split(s):
        m=re.fullmatch(r"(\d+)\s*[-–—]\s*(.+)",s)
        return (m.group(1),m.group(2)) if m else ("",s)
    split_column=len(descriptors)==2 and any(split(r[descriptors[-1]])[0] for r in rows)
    added=[ITEM,LEVEL]+([CODE,DESC] if split_column else [])
    out=io.StringIO(newline="")
    writer=csv.DictWriter(out,fieldnames=fields+added)
    writer.writeheader()
    keys=Counter(); items=set(); group_only=0; code_items=defaultdict(set); periods=set()
    for r in rows:
        values=[r[f] for f in descriptors]
        if not values[0] or any(v is None for v in values):raise ValueError("Descritor inválido.")
        level="grupo_sem_detalhe" if len(values)==2 and not values[1] else "item_detalhado"
        # Stable within the source schema, independent of position and amounts.
        # The key is a source item identity, not an official accounting code.
        identity="item:"+digest(json.dumps([descriptors,level,values],ensure_ascii=False,separators=(",",":")))
        y,m=int(r["Ano"]),int(r["Mes"])
        if not 1900<=y<=2099 or not 1<=m<=12:raise ValueError("Período inválido.")
        keys[(identity,y,m)]+=1;items.add(identity);periods.add((y,m))
        group_only+=level=="grupo_sem_detalhe"
        r.update({ITEM:identity,LEVEL:level})
        if split_column:
            code,description=split(values[-1])
            r.update({CODE:code,DESC:description})
            if code:code_items[(values[0],code)].add(identity)
        writer.writerow(r)
    roles={descriptors[0]:"category",**({descriptors[1]:"description"} if len(descriptors)==2 else {}),
           "Ano":"time_component","Mes":"time_component","Valor":"measure",
           "Linha_Origem":"description","Coluna_Origem":"description",ITEM:"identifier",LEVEL:"category"}
    if split_column:roles.update({CODE:"description",DESC:"description"})
    return out.getvalue().encode("utf-8"),{**report,"version":VERSION,"fields":fields+added,"field_roles":roles,
        "descriptor_fields":descriptors,"lineage_fields":list(LINEAGE),"item_fields":[*descriptors,LEVEL]+([CODE,DESC] if split_column else []),
        "grain_fields":[ITEM,"Ano","Mes"],"item_count":len(items),"distinct_periods":len(periods),
        "group_only_rows":group_only,"detail_observation_rows":len(rows)-group_only,
        "distinct_grain":len(keys),"duplicate_grain_rows":len(rows)-len(keys),
        "code_conflict_groups":sum(len(v)>1 for v in code_items.values()),
        "note":"Item_Origem representa a combinação literal de descritores e nível de detalhe, não código contábil oficial. Ano e Mês são componentes do mesmo período. Linhagem não é medida. Aditividade e semântica do valor exigem revisão."}

def roles_for(source):
    if not source.get("structural_parent"):return {}
    report=source.get("structural_report") or {}
    if report.get("version")==VERSION:return report.get("field_roles",{})
    # Previously generated v1 normalized source: protect known lineage even
    # before the enriched version is generated. Never apply based on name alone.
    if report.get("version")=="year-month-unpivot-v1":
        fields=report.get("fields",[])
        if fields[-5:]==BASE_FIELDS:
            ids=fields[:-5]
            return {**{f:"category" if i==0 else "description" for i,f in enumerate(ids)},
                "Ano":"time_component","Mes":"time_component","Valor":"measure",
                **{f:"description" for f in LINEAGE}}
    return {}

def current(source):
    return bool(source.get("structural_parent") and (source.get("structural_report") or {}).get("version")==VERSION)

def correct_fields(source,fields):
    roles=roles_for(source)
    return [{**f,"semantic_role_candidate":roles[f["original_name"]],"is_candidate_key":False,
             "structural_role":roles[f["original_name"]],
             "technical_lineage":f["original_name"] in LINEAGE}
            if f["original_name"] in roles else f for f in fields]

def enforce_fields(source,fields):
    result=correct_fields(source,fields)
    # Existing semantic memory must not overwrite explicit derived structure.
    return [{**f,"domain_semantics":None} if f.get("structural_role") and
            (f.get("domain_semantics") or {}).get("role")!=f["structural_role"] else f for f in result]

def proposal(source,result,mode):
    if not roles_for(source):return result
    if mode!="dimensional":return result
    report=source["structural_report"]
    fact=next(t for t in result["tables"] if t["kind"]=="fact_candidate")
    rows={f["name"]:f for f in fact["fields"]}
    for name,role in roles_for(source).items():
        if name not in rows:continue
        f=rows[name];f["role"]="technical_lineage" if name in LINEAGE else role
        f["key_candidate"]=False
        f["structural_evidence"]="Derivado da transformação estrutural confirmada; não é definição normativa."
        if name in LINEAGE:f["aggregation"]="not_applicable"
    time=["Ano","Mes"]
    descriptors=report.get("item_fields") or [n for n in report["fields"][:-5]]
    item=([ITEM] if current(source) else [])+descriptors
    fact["fields"]=[rows[n] for n in ([ITEM] if current(source) else [])+time+["Valor"]+list(LINEAGE) if n in rows]
    fact["measures"]=["Valor"];fact["dimension_axes"]=([ITEM] if current(source) else descriptors)+time
    fact["unresolved"]=[];fact["candidate_keys"]=[]
    fact["grain"]="uma observação por item da fonte e período mensal — hipótese a validar"
    result["tables"]=[fact];result["relationships"]=[]
    for title,fields,axis in [("Dimensão candidata · Tempo",time,"Ano + Mes"),
        ("Dimensão candidata · Item de origem",item,ITEM if current(source) else " + ".join(descriptors))]:
        result["tables"].append({"name":title,"kind":"dimension_candidate","fields":[rows[n] for n in fields if n in rows],
            "candidate_keys":[],"grain":"não confirmado"})
        result["relationships"].append({"from":fact["name"],"to":title,"field":axis,"status":"eixo estrutural; chave/cardinalidade requer validação"})
    result["warnings"]+=["Linha_Origem e Coluna_Origem são rastreabilidade, não medidas.",
        "A identidade do item inclui descritores e nível de detalhe; não constitui código oficial.",
        "Valor pode representar fluxo, estoque, acumulado ou outra natureza. Agregação não confirmada."]
    if not current(source):result["warnings"].append("Versão anterior: abra a planilha original e gere a versão analítica enriquecida antes de confirmar o grão.")
    result["structural_model"]={"version":report.get("version"),"grain_fields":report.get("grain_fields",[]),"item_count":report.get("item_count"),
        "group_only_rows":report.get("group_only_rows"),"duplicate_grain_rows":report.get("duplicate_grain_rows"),"code_conflict_groups":report.get("code_conflict_groups")}
    return result

def grain(reader,source,version):
    from core.grain.models import (GrainCandidate,GrainDiscoveryReport,GrainClassification,
        GrainDiscoveryStatus,CandidateStatus,ObservedFunctionalDependency)
    a=reader.artifact
    by_name={f.source_name:f.source_field_id for f in a.schema_fields}
    report=source["structural_report"]
    fields=report["grain_fields"]; attrs=report["item_fields"]
    if fields!=[ITEM,"Ano","Mes"] or any(n not in by_name for n in fields+attrs):raise ValueError("Contrato estrutural incompatível.")
    counts=Counter();complete=0;total=0;relationships={n:defaultdict(set) for n in attrs}
    for chunk in reader.iter_chunks(columns=set(fields+attrs)):
        for row in chunk:
            total+=1
            values=tuple(row[n] for n in fields)
            if any(v is None or v=="" for v in values):continue
            complete+=1;counts[values]+=1
            for n in attrs:relationships[n][values[0]].add(row[n])
    if total!=a.row_count:raise ValueError("Contagem preparada divergente.")
    distinct=len(counts); ok=total>0 and complete==distinct==total
    c=GrainCandidate(candidate_id="gc:"+digest("|".join(by_name[n] for n in fields))[:16],
        human_readable_description="Uma observação mensal de um item identificado pelos descritores originais e seu nível de detalhe.",
        candidate_fields=[by_name[n] for n in fields],row_count=total,complete_row_count=complete,distinct_count=distinct,
        duplicate_count=complete-distinct,uniqueness_ratio=distinct/complete if complete else 0,
        coverage_ratio=complete/total if total else 0,null_ratio=(total-complete)/total if total else 1,
        stability=0,confidence=.85 if ok else .35,
        business_process_compatibility="SOURCE_ITEM_PERIOD_REQUIRES_BUSINESS_REVIEW",
        evidence=["Cobertura e unicidade verificadas em todas as linhas preparadas.",
            "Item_Origem deriva de descritores e nível de detalhe, sem coordenadas ou valores monetários.",
            "O período mensal é composto por Ano e Mes. Não é chave oficial nem identidade longitudinal confirmada."],
        counter_evidence=[] if ok else ["A combinação não é completa e única. Não confirme o grão."],
        status=CandidateStatus.RECOMMENDED if ok else CandidateStatus.PROPOSED)
    fds=[]
    for n,groups in relationships.items():
        if groups and all(len(v)==1 for v in groups.values()):
            fds.append(ObservedFunctionalDependency(determinant=[by_name[ITEM]],dependent=by_name[n],support=complete,violations=0,confidence=1))
    return GrainDiscoveryReport(grain_discovery_report_id=str(uuid4()),source_document_id=a.source_document_id,
        prepared_dataset_id=a.prepared_dataset_id,prepared_dataset_version=a.version,prepared_dataset_fingerprint=a.fingerprint,
        analysis_id=a.analysis_id,status=GrainDiscoveryStatus.NEEDS_VALIDATION if ok else GrainDiscoveryStatus.INSUFFICIENT_EVIDENCE,
        dataset_row_count=total,candidate_count=1,grain_classification=GrainClassification.SINGLE_GRAIN if ok else GrainClassification.INSUFFICIENT_EVIDENCE,
        grain_candidates=[c],functional_dependencies=fds,recommended_candidate_id=c.candidate_id if ok else None,
        confidence=c.confidence,candidate_limit_configured=1,version=version,engine_version="structural-monthly-grain-v2")

def dimensional_constraints(artifact,source):
    from core.quality.models import IdentifierConstraint
    return {f.source_field_id:IdentifierConstraint(technical_key=True) for f in artifact.schema_fields
            if roles_for(source) and f.source_name in LINEAGE}

def refine_dimensional(result,artifact,source):
    from core.dimensional.models import DimensionRole
    from core.grain.models import MeasureAggregationHint
    ids={f.source_name:f.source_field_id for f in artifact.schema_fields}
    report=source["structural_report"]
    period=[ids["Ano"],ids["Mes"]]
    for dim in result.dimension_candidates:
        if set(dim.source_fields)==set(period):
            dim.name="tempo_mensal";dim.human_readable_name="Tempo mensal"
            dim.business_identifier_fields=period;dim.business_key_candidates=period
            dim.cardinality=report["distinct_periods"];dim.hierarchy_candidates=[period]
            dim.role=DimensionRole.REGULAR_DIMENSION;dim.role_playing_roles=[];dim.conformed_candidate=False
            dim.suggested_surrogate_key_name="tempo_mensal_sk"
            dim.evidence=["Ano + Mes formam um período mensal composto, sem dia inventado."]
        elif ids[ITEM] in dim.source_fields:
            dim.human_readable_name="Item de origem"
    result.role_playing_candidates=[d.dimension_candidate_id for d in result.dimension_candidates if d.role_playing_roles]
    result.conformed_candidates=[c for c in result.conformed_candidates if any(d.dimension_candidate_id==c.dimension_candidate_id and d.conformed_candidate for d in result.dimension_candidates)]
    result.recommended_structure.dimensions=[d.human_readable_name for d in result.dimension_candidates]
    result.recommended_structure.conformed_candidates=[d.human_readable_name for d in result.dimension_candidates if d.conformed_candidate]
    for m in result.measure_candidates:
        m.additivity=MeasureAggregationHint.REQUIRES_VALIDATION;m.aggregation_hint=MeasureAggregationHint.REQUIRES_VALIDATION
        m.measure_modeling_warning="Natureza do valor mensal (fluxo, estoque, acumulado) ainda não confirmada."
    return result

def self_test():
    class Tests(unittest.TestCase):
        def fixture(self):
            fields=["Grupo","Classificação"]+BASE_FIELDS
            raw=("Grupo,Classificação,Ano,Mes,Valor,Linha_Origem,Coluna_Origem\n"
                 "A,001 - Um,2025,1,10,3,4\nA,001 - Outro,2025,1,20,4,4\nB,,2025,1,,5,4\n"
                 "A,001 - Um,2025,2,12,3,5\n").encode()
            return enrich_csv(raw,{"fields":fields,"output_rows":4})
        def test_key_and_level(self):
            raw,r=self.fixture();rows=list(csv.DictReader(io.StringIO(raw.decode())))
            self.assertEqual(r["distinct_grain"],4);self.assertEqual(r["item_count"],3)
            self.assertEqual(r["code_conflict_groups"],1);self.assertEqual(r["group_only_rows"],1)
            self.assertEqual(rows[0][ITEM],rows[3][ITEM]);self.assertNotEqual(rows[0][ITEM],rows[1][ITEM])
            self.assertEqual(rows[0][CODE],"001");self.assertEqual(rows[2][CODE],"")
            self.assertEqual(rows[2]["Valor"],"");self.assertEqual(rows[2][LEVEL],"grupo_sem_detalhe")
        def test_roles_scoped(self):
            _,r=self.fixture()
            self.assertEqual(roles_for({"structural_report":r}),{})
            self.assertEqual(roles_for({"structural_parent":"a","structural_report":r})["Linha_Origem"],"description")
        def test_duplicate_does_not_create_fake_key(self):
            raw,r=self.fixture(); rows=list(csv.DictReader(io.StringIO(raw.decode())))
            original=r["fields"][:-4]
            out=io.StringIO(newline="");w=csv.DictWriter(out,fieldnames=original,extrasaction="ignore");w.writeheader()
            w.writerows([rows[0],{**rows[0],"Linha_Origem":"999","Valor":"15"}])
            _,rr=enrich_csv(out.getvalue().encode(),{"fields":original,"output_rows":2})
            self.assertEqual(rr["duplicate_grain_rows"],1)
    return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1

if __name__=="__main__":raise SystemExit(self_test())
