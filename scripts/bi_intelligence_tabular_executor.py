"""Isolated, bounded tabular plan executor. No arbitrary code, SQL, writes or publication.
The caller supplies candidate semantics; numerical checks do not prove their meaning.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal,InvalidOperation,localcontext
import re

MONTHS={x:i for i,names in enumerate(("jan janeiro","fev fevereiro","mar março","abr abril","mai maio","jun junho","jul julho","ago agosto","set setembro","out outubro","nov novembro","dez dezembro"),1) for x in names.split()}

def require(ok,msg):
    if not ok:raise ValueError(msg)

def number(v):
    if v is None or v=="":return None
    require(not isinstance(v,bool),"Medida booleana.")
    try:n=Decimal(str(v))
    except (InvalidOperation,ValueError):raise ValueError("Medida não numérica.") from None
    require(n.is_finite() and abs(n.adjusted())<=30 and abs(n.as_tuple().exponent)<=20,"Medida fora do limite.")
    return n

def month(v):
    s=str(v).strip()
    require(re.fullmatch(r"(?:19|20)\d{2}-(?:0[1-9]|1[0-2])",s) is not None,"Período não reconhecido.")
    return s

def year(v):
    s=str(v).strip()
    require(re.fullmatch(r"(?:19|20)\d{2}(?:\.0+)?",s) is not None,"Ano sem evidência.")
    return int(s.split(".")[0])

def idx(v,limit):
    require(type(v) is int and 1<=v<=limit,"Coordenada inválida.")
    return v-1

def cell(rows,r,c):
    rr=rows[idx(r,len(rows))]
    return rr[idx(c,len(rr))]

def key(v):
    require(v is not None and str(v).strip()!="","Chave vazia.")
    require(not isinstance(v,bool),"Chave inválida.")
    return str(v).strip()

def fields(obj,expected):
    require(isinstance(obj,dict) and set(obj)==set(expected),"Contrato inválido.")

def literal_period(rows,period,merges,header):
    """A year spanning columns requires an actual horizontal merge.
    All periods come from cells, not model-generated date strings.
    """
    fields(period,("column","year_row","year_column"))
    c=period["column"];v=cell(rows,header,c)
    if period["year_row"] is None:
        require(period["year_column"] is None,"Ano inconsistente.")
        return month(v)
    yrow=period["year_row"];yc=period["year_column"]
    require(type(yrow) is int and yrow<header,"Ano fora do cabeçalho.")
    if yc!=c:
        require(any(a==yrow==d and start==yc and start<=c<=end
                    for a,start,d,end in merges),"Ano de outra coluna sem mesclagem comprovada.")
    y=year(cell(rows,yrow,yc));m=MONTHS.get(str(v).strip().casefold())
    require(m is not None,"Mês sem evidência.")
    return "%04d-%02d"%(y,m)

def execute(sheets,plan):
    # Bound numbers and rows; sufficient precision for all allowed sums.
    with localcontext() as ctx:
        ctx.prec=80
        return _execute(sheets,plan)

def _execute(sheets,plan):
    """All sheet/row/column coordinates are 1-based. In-memory only.
    sheets contains actual observed rows and verified merge coordinates.
    This pilot supports one measure and at most one many-to-one dimension.
    """
    require(isinstance(sheets,dict) and 1<=len(sheets)<=5,"Quantidade de abas fora do piloto.")
    require(sum(len(r) for s in sheets.values() for r in s["rows"])<=100_000,"Limite de células.")
    fields(plan,("status","shape","sheet","header","row_start","key_column","date_column","category_column",
                 "value_column","periods","total_rows","lookup","aggregation","unknowns"))
    shape=plan["shape"];status=plan["status"]
    require(shape in ("matrix","events","related_tables"),"Estrutura desconhecida.")
    if status=="insufficient":
        require(isinstance(plan["unknowns"],list) and len(plan["unknowns"])>0 and
                all(isinstance(x,str) and x.strip() and len(x)<=100 for x in plan["unknowns"]),"Lacuna não informada.")
        return {"status":"insufficient","shape":shape,"required_unknowns":plan["unknowns"],"actions":[]}
    require(status=="candidate" and plan["unknowns"]==[],"Plano não analisável.")
    agg=plan["aggregation"]
    require(agg in ("sum","last_period"),"Agregação não confirmada.")
    require(isinstance(plan["sheet"],str) and plan["sheet"] in sheets,"Aba inexistente.")
    source=sheets[plan["sheet"]];rows=source["rows"]
    header=plan["header"];start=plan["row_start"]
    idx(header,len(rows));idx(start,len(rows))
    require(start==header+1,"Linhas após cabeçalho não podem ser omitidas.")
    require(isinstance(plan["total_rows"],list) and all(type(r) is int and start<=r<=len(rows) for r in plan["total_rows"]),"Total fora da área de dados.")
    totals=set(plan["total_rows"])
    require(len(totals)==len(plan["total_rows"]),"Total repetido.")
    records=[];lineage=[];keys=set();monthly=defaultdict(list);excluded=[];relationships=[]
    def add(record,identity,period,row,col):
        require(identity not in keys,"Grão incompleto ou duplicado.")
        keys.add(identity);records.append(record)
        lineage.append({"sheet":plan["sheet"],"row":row,"column":col})
        monthly[period].append(record[-1])
    if shape=="matrix":
        require(plan["lookup"] is None and plan["date_column"] is None and plan["category_column"] is None and plan["value_column"] is None,"Plano de matriz inconsistente.")
        require(isinstance(plan["periods"],list) and 1<=len(plan["periods"])<=120,"Períodos inválidos.")
        k=plan["key_column"];cell(rows,header,k)
        periods=[(p["column"],literal_period(rows,p,source.get("merges",[]),header)) for p in plan["periods"]]
        require(len({c for c,_ in periods})==len(periods)==len({m for _,m in periods}),"Período ou coluna duplicada.")
        require(k not in {c for c,_ in periods},"Chave em coluna de medida.")
        # Never silently drop populated data columns or rows.
        allowed={k}|{c for c,_ in periods}
        require(all(v is None or v=="" or i in allowed for row in rows[start-1:] for i,v in enumerate(row,1)),"Coluna de dados omitida.")
        for ri in range(start,len(rows)+1):
            if ri in totals:continue
            item=key(cell(rows,ri,k))
            require(item.casefold() not in ("total","total geral"),"Total não declarado no plano.")
            for c,p in periods:add([item,p,number(cell(rows,ri,c))],(item,p),p,ri,c)
        require(len(totals)<=1,"Subtotais múltiplos exigem reconciliação hierárquica adicional.")
        for ri in sorted(totals):
            require(str(cell(rows,ri,k)).strip().casefold() in ("total","total geral"),"Rótulo de total não reconhecido.")
            for c,p in periods:
                reported=number(cell(rows,ri,c));actual=[n for n in monthly[p] if n is not None]
                require(reported is not None and actual and abs(reported-sum(actual,Decimal(0)))<=Decimal("0.01"),"Total original não reconciliado.")
            excluded.append({"sheet":plan["sheet"],"row":ri,"reason":"total"})
    else:
        require(plan["periods"]==[] and totals==set(),"Plano de eventos não permite períodos em colunas ou exclusões.")
        k,d,g,v=(plan[x] for x in ("key_column","date_column","category_column","value_column"))
        require(len({k,d,g,v})==4,"Colunas de eventos não distintas.")
        for c in (k,d,g,v):cell(rows,header,c)
        require(all(x is None or x=="" or i in {k,d,g,v} for row in rows[start-1:] for i,x in enumerate(row,1)),"Coluna de dados omitida.")
        for ri in range(start,len(rows)+1):
            ident=key(cell(rows,ri,k));day=str(cell(rows,ri,d))
            require(ident.casefold() not in ("total","total geral"),"Total não permitido no plano de eventos.")
            try:day=date.fromisoformat(day).isoformat()
            except ValueError:raise ValueError("Data sem formato ISO inequívoco.") from None
            require(1900<=int(day[:4])<=2099,"Data fora do piloto.")
            add([ident,day,key(cell(rows,ri,g)),number(cell(rows,ri,v))],(ident,),day[:7],ri,v)
        if shape=="related_tables":
            lookup=plan["lookup"];fields(lookup,("sheet","header","key_column"))
            require(lookup["sheet"] in sheets and lookup["sheet"]!=plan["sheet"],"Dimensão inválida.")
            dim=sheets[lookup["sheet"]]["rows"];h=lookup["header"];dc=lookup["key_column"]
            target_field=key(cell(dim,h,dc));source_field=key(cell(rows,header,g))
            vals=[key(cell(dim,i,dc)) for i in range(h+1,len(dim)+1)]
            require(len(vals)==len(set(vals)),"Dimensão não única.")
            orphans={r[2] for r in records}-set(vals)
            require(not orphans,"Referências sem dimensão.")
            relationships=[{"source_sheet":plan["sheet"],"source_field":source_field,"target_sheet":lookup["sheet"],
                "target_field":target_field,"cardinality":"many_to_one","observed_orphans":0}]
            dimension_rows=len(vals)
        else:require(plan["lookup"] is None,"Relacionamento não declarado.")
    require(records and len(records)<=49_999,"Quantidade de registros fora do piloto.")
    # Unknown values remain unknown. Sums over observations never impute zero.
    sums={p:sum((v for v in vs if v is not None),Decimal(0)) if any(v is not None for v in vs) else None for p,vs in sorted(monthly.items())}
    result={"status":"candidate","shape":shape,"aggregation":agg,"records":records,"monthly_totals":sums,
            "lineage":lineage,"excluded_rows":excluded,"relationships":relationships,
            "grain_observed":{"rows":len(records),"distinct_keys":len(keys)},
            "missing_values":sum(r[-1] is None for r in records),"actions":[],
            "note":"Unicidade e aritmética observadas; natureza, aditividade, semântica e relação de negócio ainda requerem evidência."}
    if agg=="sum":result["numeric_total"]=sum((v for v in sums.values() if v is not None),Decimal(0)) if any(v is not None for v in sums.values()) else None
    else:result["closing_total"]=sums[max(sums)]
    if relationships:result["dimension_rows"]=dimension_rows
    return result
