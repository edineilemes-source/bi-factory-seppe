"""Conservative year/month cross-tab normalization. No implicit subtotal removal.
Original and derived sources remain separate; exclusions require reconciliation and confirmation.
"""
import base64
import csv
import io
import re
import unittest
from collections import Counter,defaultdict
from decimal import Decimal,InvalidOperation
from threading import Lock
from pathlib import Path
from bi_knowledge_compiler import key,digest

VERSION="year-month-unpivot-v1"
LOCK=Lock()
MONTHS={x:i for i,names in enumerate(("jan janeiro","fev fevereiro","mar marco","abr abril","mai maio","jun junho","jul julho","ago agosto","set setembro","out outubro","nov novembro","dez dezembro"),1) for x in names.split()}
MAX_CELLS=1_000_000
MAX_OUTPUT_ROWS=49_999

def empty(v):
    return v is None or isinstance(v,str) and not v.strip()

def val(row,col):
    return row[col] if col<len(row) else None

def year(v):
    if isinstance(v,bool):return None
    s=str(v).strip()
    return int(s.split(".")[0]) if re.fullmatch(r"(?:19|20)\d{2}(?:\.0+)?",s) else None

def number(v):
    if empty(v) or isinstance(v,str) and v.strip() in ("-","–","—"):return None
    if isinstance(v,bool):raise ValueError("Valor booleano em coluna mensal.")
    try:
        n=Decimal(str(v).strip())
        if not n.is_finite() or abs(n.adjusted())>100 or abs(n.as_tuple().exponent)>100:raise InvalidOperation()
        return n
    except (InvalidOperation,ValueError):
        raise ValueError("Valor mensal não numérico; revise a estrutura antes de transformar.") from None

def detect(rows,width):
    # Only explicit years, one unique month per year, contiguous monthly block.
    # Do not forward-fill blank years: they may represent a different metric.
    for h in range(1,min(10,len(rows))):
        cols=[(c,MONTHS[key(str(val(rows[h],c)))]) for c in range(width) if key(str(val(rows[h],c))) in MONTHS]
        if len(cols)<2:continue
        periods=[(c,year(val(rows[h-1],c)),m) for c,m in cols]
        if all(y is None for _,y,_ in periods) and not any(key(str(v)) in ("ano","year") for v in rows[h-1]):continue
        if any(y is None for _,y,_ in periods):
            return {"status":"blocked","reason":"Meses detectados, mas o ano não está explícito em todas as colunas. Cabeçalho mesclado/ambíguo exige revisão."}
        start=periods[0][0]
        if [c for c,_,_ in periods]!=list(range(start,width)) or len({(y,m) for _,y,m in periods})!=len(periods):
            return {"status":"blocked","reason":"Períodos repetidos ou colunas adicionais misturadas aos meses. Não é seguro normalizar automaticamente."}
        if any(empty(val(rows[h],c)) and any(not empty(val(row,c)) for row in rows[h+1:]) for c in range(start)):
            return {"status":"blocked","reason":"Coluna descritiva sem cabeçalho; nenhum dado será descartado."}
        identifiers=[(c,str(val(rows[h],c)).strip()) for c in range(start) if not empty(val(rows[h],c))]
        # An axis label with no values below is not a dimension.
        identifiers=[(c,n) for c,n in identifiers if any(not empty(val(row,c)) for row in rows[h+1:])]
        if not identifiers or len({key(n) for _,n in identifiers})!=len(identifiers) or any(key(n) in {"ano","mes","valor","linha origem","coluna origem"} for _,n in identifiers):
            return {"status":"blocked","reason":"Identificadores ausentes, repetidos ou reservados."}
        # The current hierarchy pilot supports one or two descriptor columns.
        if len(identifiers)>2:
            return {"status":"blocked","reason":"Mais de dois identificadores; a hierarquia precisa de revisão."}
        return {"status":"candidate","header":h,"periods":periods,"identifiers":identifiers}
    return {"status":"not_applicable"}

def inspect_rows(rows,width):
    layout=detect(rows,width)
    if layout["status"]!="candidate":return layout,None
    h=layout["header"]; periods=layout["periods"]; ids=layout["identifiers"]
    data=[]
    for i,row in enumerate(rows[h+1:],h+2):
        descriptors=[str(val(row,c)).strip() if not empty(val(row,c)) else "" for c,_ in ids]
        if not any(descriptors) and all(empty(val(row,c)) for c,_,_ in periods):continue
        try:values=[number(val(row,c)) for c,_,_ in periods]
        except ValueError as e:return {"status":"blocked","reason":str(e)+" Linha "+str(i)},None
        data.append({"line":i,"descriptors":descriptors,"values":values})
    if not data:return {"status":"blocked","reason":"Nenhuma linha de dados encontrada."},None
    groups=defaultdict(list); summaries=defaultdict(list); grand=[]; leaves=[]
    if len(ids)==2:
        for row in data:
            a,b=row["descriptors"]
            if not a and not b:grand.append(row)
            elif not a:return {"status":"blocked","reason":"Detalhe sem grupo na linha "+str(row["line"])},None
            elif b:groups[a].append(row);leaves.append(row)
            else:summaries[a].append(row)
    else:
        for row in data:
            if not row["descriptors"][0]:grand.append(row)
            elif key(row["descriptors"][0]) in ("total","total geral","subtotal"):
                grand.append(row)
            else:leaves.append(row)
    def reconciles(total,children):
        # Nulls and dashes remain null in output; only numeric cells participate
        # in comparison. All-null periods cannot prove a subtotal.
        verified=0
        for p,t in enumerate(total["values"]):
            vals=[x["values"][p] for x in children if x["values"][p] is not None]
            if t is None and not vals:continue
            if t is None:return False
            if not vals:
                if t!=0:return False
                continue
            if abs(t-sum(vals,Decimal(0)))>Decimal("0.01"):return False
            verified+=1
        return verified>0
    excluded=[];standalone=0
    for group,totals in summaries.items():
        children=groups.get(group,[])
        if len(totals)!=1:return {"status":"blocked","reason":"Mais de um subtotal candidato para o mesmo grupo."},None
        row=totals[0]
        if not children:leaves.append(row);standalone+=1
        elif reconciles(row,children):excluded.append({"line":row["line"],"kind":"subtotal_reconciled"})
        else:return {"status":"blocked","reason":"Subtotal não reconciliado na linha "+str(row["line"])},None
    if grand:
        if len(grand)!=1 or not reconciles(grand[0],leaves):
            return {"status":"blocked","reason":"Total geral não reconciliado. Nenhum registro será excluído."},None
        excluded.append({"line":grand[0]["line"],"kind":"grand_total_reconciled"})
    if not leaves or len(leaves)*len(periods)>MAX_OUTPUT_ROWS:
        return {"status":"blocked","reason":"Quantidade de registros fora do limite do piloto (49.999)."},None
    names=[n for _,n in ids]+["Ano","Mes","Valor","Linha_Origem","Coluna_Origem"]
    out=io.StringIO(newline="")
    writer=csv.writer(out);writer.writerow(names)
    duplicates=Counter(tuple(r["descriptors"]) for r in leaves)
    nulls=0; numeric=0
    for row in sorted(leaves,key=lambda r:r["line"]):
        for (col,y,m),v in zip(periods,row["values"]):
            if v is None:nulls+=1
            else:numeric+=1
            writer.writerow(row["descriptors"]+[y,m,"" if v is None else format(v,"f"),row["line"],col+1])
    raw=out.getvalue().encode("utf-8")
    report={"status":"candidate","version":VERSION,"header_rows":[h,h+1],"period_count":len(periods),
        "first_period":"%04d-%02d"%min((y,m) for _,y,m in periods),"last_period":"%04d-%02d"%max((y,m) for _,y,m in periods),
        "original_rows":len(data),"detail_rows":len(leaves),"standalone_groups":standalone,"excluded":excluded,
        "output_rows":len(leaves)*len(periods),"numeric_cells":numeric,"missing_cells":nulls,
        "duplicate_descriptor_groups":sum(v>1 for v in duplicates.values()),"fields":names,
        "note":"Unpivot candidato. Totais reconciliados em cada período; hífen/vazio permanece nulo. Valor mensal, unidade, aditividade e grão de negócio ainda exigem revisão. Linha_Origem e Coluna_Origem são linhagem técnica, não medidas."}
    return report,raw

def source_input(pid,aid):
    import bi_knowledge_domains as d
    import bi_factory_analytics_adapter as a
    from bi_domain_pipeline import source_bytes
    reg=d.load(pid);source=d.source_for(reg,aid)
    record=a.repository().get_analysis(a._validated_id(aid))
    if record is None:raise ValueError("Análise não encontrada.")
    name,raw=source_bytes(a,record)
    return reg,source,record,name,raw

def inspect_source(pid,aid):
    from core.ingestion.file_loader import load_tabular_file
    reg,source,record,name,raw=source_input(pid,aid)
    if source.get("structural_parent") or Path(name).suffix.lower() not in (".xlsx",".xlsm"):
        return {"status":"not_applicable"},None
    profile=record.report.observed_profile
    if len(profile.sheets)!=1:return {"status":"not_applicable"},None
    sh=profile.sheets[0]
    if sh.approximate_row_count*len(sh.fields)>MAX_CELLS:
        if any(key(f.original_name) in MONTHS for f in sh.fields):return {"status":"blocked","reason":"Matriz mensal excede limite estrutural."},None
        return {"status":"not_applicable"},None
    wb=load_tabular_file(name,raw,sample_rows=None)
    if len(wb.sheets)!=1:return {"status":"not_applicable"},None
    sheet=wb.sheets[0]
    width=max(sheet.approximate_column_count,max((len(row) for row in sheet.rows),default=0))
    if max(sheet.approximate_row_count,len(sheet.rows))*width>MAX_CELLS:return {"status":"blocked","reason":"Fonte excede limite estrutural."},None
    report,derived=inspect_rows(sheet.rows,width)
    if report["status"]=="candidate":
        from bi_structural_model import enrich_csv, VERSION as MODEL_VERSION
        derived,report=enrich_csv(derived,report)
        report["sheet"]=sheet.name
        report["source_hash"]=record.source_document_id
        report["review_token"]=digest(record.source_document_id+"|"+MODEL_VERSION+"|"+digest(derived.decode("utf-8")))
        existing=next((s for s in reg["sources"] if s.get("structural_parent")==aid and s.get("structural_token")==report["review_token"]),None)
        if existing:report["derived_analysis_id"]=existing["analysis_id"]
    return report,derived

def preview(pid,data):
    return inspect_source(pid,data.get("analysis_id"))[0]

def normalize(pid,data):
    import bi_knowledge_domains as d
    import bi_factory_analytics_adapter as a
    from bi_data_intake import metadata
    aid=data.get("analysis_id")
    if data.get("confirmed") is not True:raise ValueError("Confirme a transformação e as exclusões reconciliadas.")
    if not LOCK.acquire(blocking=False):raise ValueError("Outra transformação está em andamento.")
    try:
        report,raw=inspect_source(pid,aid)
        if report["status"]!="candidate" or data.get("review_token")!=report["review_token"]:
            raise ValueError("Estrutura não confirmada ou alterada; analise novamente.")
        if report.get("derived_analysis_id"):
            return d.snapshot(pid,report["derived_analysis_id"])
        p,project,path=d.context(pid)
        reg=d.load(pid);parent=d.source_for(reg,aid);dom=d.domain(reg,parent["domain_id"])
        if dom.get("provisional"):raise ValueError("Confirme o assunto antes de normalizar.")
        name=Path(parent["name"]).stem[:110]+"-normalizado-v2.csv"
        result=a.upload({"filename":name,"base64":base64.b64encode(raw).decode(),
            "context":{"project_name":project["name"],"business_domain":dom["name"],"purpose":"Normalização temporal revisada; original "+aid}})
        meta=metadata(result["profile"],{"source_label":(parent.get("source_label") or "Fonte")[:75]+" — normalizada V2",
            "period_hint":report["first_period"]+" a "+report["last_period"]})
        with p.LOCK:
            reg=d.load(pid);current=d.source_for(reg,aid)
            if current["domain_id"]!=parent["domain_id"]:raise ValueError("Domínio alterado durante a transformação.")
            reg["sources"].append({"analysis_id":result["analysis_id"],"name":name,"domain_id":dom["id"],**meta,
                "structural_parent":aid,"structural_token":report["review_token"],"structural_report":report})
            p._write(path,reg)
        return d.snapshot(pid,result["analysis_id"])
    finally:LOCK.release()

def self_test():
    class Tests(unittest.TestCase):
        def fixture(self):
            return [["","","Ano",2022,2022,2023],["Grupo","Classificação","Mês","jan","fev","jan"],
                ["","","",30,5,40],["A","","",30,5,40],["A","A1","",10,"-",15],["A","A2","",20,5,25]]
        def test_unpivot(self):
            r,raw=inspect_rows(self.fixture(),6)
            self.assertEqual(r["status"],"candidate")
            self.assertEqual(r["output_rows"],6)
            self.assertEqual(r["missing_cells"],1)
            self.assertEqual(len(r["excluded"]),2)
            self.assertEqual(r["first_period"],"2022-01")
            self.assertEqual(r["last_period"],"2023-01")
            self.assertIn("Grupo,Classificação,Ano,Mes,Valor,Linha_Origem,Coluna_Origem",raw.decode())
            self.assertIn("A,A1,2022,2,,5,5",raw.decode())
        def test_conflict(self):
            rows=self.fixture();rows[3][3]=31
            self.assertEqual(inspect_rows(rows,6)[0]["status"],"blocked")
        def test_missing_year(self):
            rows=self.fixture();rows[0][4]=""
            self.assertEqual(inspect_rows(rows,6)[0]["status"],"blocked")
        def test_duplicate_period(self):
            rows=self.fixture();rows[0][5]=2022
            self.assertEqual(inspect_rows(rows,6)[0]["status"],"blocked")
        def test_standalone_and_duplicate(self):
            rows=self.fixture()[0:2]+[["A","a","",1,2,3],["A","a","",4,5,6],["B","","",7,8,9]]
            r,_=inspect_rows(rows,6)
            self.assertEqual(r["detail_rows"],3)
            self.assertEqual(r["standalone_groups"],1)
            self.assertEqual(r["duplicate_descriptor_groups"],1)
        def test_plain(self):
            self.assertEqual(inspect_rows([["id","valor"],[1,2]],2)[0]["status"],"not_applicable")
    return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1

if __name__=="__main__":raise SystemExit(self_test())
