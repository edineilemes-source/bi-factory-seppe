"""Conservative conceptual model: explicit calculation clauses, not proximity.
The original catalog remains unchanged. All derived formulas are review candidates.
"""
import re
import unicodedata
import unittest
from collections import defaultdict
from bi_knowledge_compiler import key,digest
from bi_knowledge_modeling_focus import view,normname
from bi_domain_field_semantics import score

# Only known equivalent inflections; never merge a qualified measure with its base.
ALIASES={"municipios":"municipio","estados":"estado","exercicios":"exercicio",
         "exercicios financeiros":"exercicio financeiro","categorias economicas":"categoria economica",
         "fontes de recursos":"fonte de recursos","contragarantias":"contragarantia",
         "receitas correntes":"receita corrente","despesas correntes":"despesa corrente"}
def identity(name):
    n=normname(name)
    return ALIASES.get(n,n)

def node_id(kind,name):
    return digest(kind+"|"+identity(name))[:24]

def literal(text,term):
    k=key(term)
    return bool(k and re.search(r"(?<!\w)"+re.escape(k)+r"(?!\w)",key(text)))

def reference(r):
    return {"id":r["id"],"title":r["evidence"]["title"],"page":r["evidence"]["page"],
            "document_id":r["evidence"]["document_id"],"sha256":r["evidence"]["sha256"],
            "quote":r.get("quote",""),"status":r["status"]}

def presentation_evidence(e):
    return {"id":e["id"],"documento":e["title"],"pagina":e["page"],"trecho":e["quote"],
            "document_id":e["document_id"],"sha256":e["sha256"],"motor":"explicit-calculation-clause-v1",
            "status_original":"candidate","classificacao_original":"measure"}

def clean_groups(records):
    groups={}
    for g in view(records):
        kind=g["categoria_sugerida"]
        if kind not in {"entity","concept","indicator","measure","dimension","fact","fact_to_review","rule","relationship"}:continue
        n=identity(g["nomes"][0])
        if n in {"ref","refs","referencia","referencias"} or n.startswith("cal de "):continue
        if kind in {"entity","dimension"} and n.startswith(("analise fiscal de ","manual de ")):continue
        aliases=g["nomes"]
        evidence=[e for e in g["evidencias"] if any(literal(e["trecho"],a) for a in aliases)]
        if kind=="relationship":
            rel=g.get("relacao",{})
            evidence=[e for e in g["evidencias"] if all(literal(e["trecho"],rel.get(k,"")) for k in ("source","target"))]
        if not evidence:continue
        k=(kind,n)
        out=groups.setdefault(k,{**g,"chave":n,"nomes":[],"evidencias":[]})
        out["nomes"].extend(a for a in aliases if a not in out["nomes"])
        existing={(e["document_id"],e["pagina"],e["trecho"]) for e in out["evidencias"]}
        for e in evidence:
            ek=(e["document_id"],e["pagina"],e["trecho"])
            if ek not in existing:out["evidencias"].append(e);existing.add(ek)
    return list(groups.values())

def indexed_pages(pid,did):
    import bi_knowledge_domains as domains
    from bi_knowledge_compiler import project_sources
    wanted=set(domains.domain(domains.load(pid),did)["documents"])
    _,docs,index=project_sources(pid)
    for d in docs:
        entry=index.get(d["id"],{})
        if d["id"] not in wanted or entry.get("sha256")!=d["sha256"]:continue
        for p in entry.get("pages",[]):
            yield {"document_id":d["id"],"sha256":d["sha256"],"title":d["title"],"page":p["page"],"text":p["text"]}

# Explicit grammatical patterns; no indicator names or fiscal formulas built in.
CLAUSE=re.compile(r"\bindicador\s*\((?P<name>[^()\n]{2,100})\)\s+"
                  r"(?:resulta|deriva|decorre)\s+d[aeo]\s+(?P<body>[^.!?;]{8,500})\.",re.I)
DIVISION=re.compile(r"^divis[ãa]o\s+entre\s+(.+?)\s+e\s+(.+)$",re.I)
DIFFERENCE_RATIO=re.compile(r"^diferen[çc]a\s+entre\s+(.+?)\s+e\s+(.+?),?\s+dividid[ao]\s+pel[ao]\s+(.+)$",re.I)

def operand(text):
    t=text.strip(" ,")
    t=re.sub(r"^(?:o|a|os|as)\s+","",t,flags=re.I)
    # Reject ambiguous conjunctions, punctuation, prose and unsupported syntax.
    if not 1<=len(t.split())<=12 or not re.fullmatch(r"[\wÀ-ÿ -]+",t):return None
    if re.search(r"\b(?:e|ou|que|conforme|considerando|quando|sendo|entre|dividida|dividido)\b",t,re.I):return None
    if not re.search(r"[A-Za-zÀ-ÿ]",t):return None
    return t

def extract_clauses(pages,indicators):
    for page in pages:
        text=" ".join(unicodedata.normalize("NFKC",page["text"]).split())
        for m in CLAUSE.finditer(text):
            label=re.sub(r"\s+[-–—]\s+[A-Z]{1,8}$","",m.group("name")).strip()
            matched=[n for n in indicators if identity(label)==identity(n["name"]) or any(identity(label)==identity(a) for a in n["aliases"])]
            if len(matched)!=1:continue
            body=m.group("body").strip()
            d=DIFFERENCE_RATIO.fullmatch(body)
            op="difference_ratio" if d else "ratio"
            d=d or DIVISION.fullmatch(body)
            if not d:continue
            operands=[operand(v) for v in d.groups()]
            if any(v is None for v in operands) or len(set(map(identity,operands)))!=len(operands):continue
            expr=f"({operands[0]} − {operands[1]}) / {operands[2]}" if op=="difference_ratio" else f"{operands[0]} / {operands[1]}"
            quote=m.group(0)
            e={k:page[k] for k in ("document_id","sha256","title","page")}
            e.update(id=digest("|".join([page["document_id"],page["sha256"],str(page["page"]),quote])),quote=quote,status="candidate")
            yield matched[0]["id"],operands,{"text":expr,"operation":op,"operands":operands,
                "kind":"interpreted_clause","evidence":e,"status":"needs_review"}

def build(records,pages=()):
    records=[r for r in records if r["status"]!="rejected"]
    groups=clean_groups(records)
    nodes=[];lookup=defaultdict(list);edges=[];unresolved=[];req=[]
    allowed={"entity","concept","indicator","measure","dimension","fact","fact_to_review","rule"}
    for g in groups:
        kind=g["categoria_sugerida"]
        if kind not in allowed:continue
        n={"id":node_id(kind,g["chave"]),"name":g["nomes"][0],"kind":kind,
           "aliases":g["nomes"],"evidence":g["evidencias"][:3],"evidence_count":len(g["evidencias"]),"status":"candidate"}
        nodes.append(n)
        for alias in n["aliases"]:
            k=identity(alias)
            if n["id"] not in lookup[k]:lookup[k].append(n["id"])
    seen=set()
    for r in records:
        if r["kind"]!="relationship":continue
        a,b=lookup.get(identity(r.get("source","")),[]),lookup.get(identity(r.get("target","")),[])
        if len(a)!=1 or len(b)!=1 or a==b or not all(literal(r.get("quote",""),r.get(f,"")) for f in ("source","target")):
            unresolved.append({"name":r["name"],"source":r.get("source",""),"target":r.get("target",""),
                               "reason":"extremidades ausentes, ambíguas ou sem evidência literal","evidence":reference(r)})
            continue
        ident=(a[0],b[0],key(r.get("predicate","")))
        if ident in seen:continue
        seen.add(ident)
        edges.append({"from":a[0],"to":b[0],"label":r.get("predicate",""),"status":"candidate","evidence":reference(r),"cardinality":"unknown"})
    indicators=[n for n in nodes if n["kind"]=="indicator"]
    measures={identity(n["name"]):n for n in nodes if n["kind"]=="measure"}
    formulas=defaultdict(list);derived_inputs=defaultdict(dict)
    for iid,operands,formula in extract_clauses(pages,indicators):
        if len(formulas[iid])>=8:continue
        if any(f["text"]==formula["text"] and f["evidence"]["document_id"]==formula["evidence"]["document_id"] and f["evidence"]["page"]==formula["evidence"]["page"] for f in formulas[iid]):continue
        formulas[iid].append(formula)
        for operand_name in operands:
            k=identity(operand_name)
            n=measures.get(k)
            if n is None:
                n={"id":node_id("measure",operand_name),"name":operand_name,"kind":"measure","aliases":[operand_name],
                   "evidence":[presentation_evidence(formula["evidence"])],"evidence_count":1,"status":"candidate"}
                nodes.append(n);measures[k]=n
            item=derived_inputs[iid].setdefault(n["id"],{"name":n["name"],"node_id":n["id"],"status":"calculation_clause_candidate","evidence":[]})
            if len(item["evidence"])<3:item["evidence"].append(formula["evidence"])
            ident=(iid,n["id"],"componente de calculo")
            if ident not in seen:
                seen.add(ident);edges.append({"from":iid,"to":n["id"],"label":"componente de cálculo",
                    "status":"calculation_clause_candidate","evidence":formula["evidence"],"cardinality":"not_applicable"})
    for indicator in indicators:
        iid=indicator["id"];inputs=list(derived_inputs[iid].values())
        # Only explicit calculation/ dependency predicates qualify; other semantic links remain in graph.
        for measure in measures.values():
            if measure["id"] in derived_inputs[iid]:continue
            links=[e for e in edges if {e["from"],e["to"]}=={iid,measure["id"]}
                   and key(e["label"]) in {"depende de","calculado com","calculada com","componente de calculo","calculado a partir de"}]
            if links:inputs.append({"name":measure["name"],"node_id":measure["id"],"status":"relationship_candidate","evidence":[e["evidence"] for e in links[:2]]})
        literal_formulas=[{"text":r["formula"],"kind":"literal","evidence":reference(r)} for r in records
                  if r["kind"]=="indicator" and identity(r["name"])==identity(indicator["name"])
                  and r.get("formula") and " ".join(r["formula"].split()) in " ".join(r.get("quote","").split())]
        req.append({"indicator":indicator["name"],"node_id":iid,"inputs":inputs,
                    "formula_candidates":formulas[iid]+literal_formulas[:3],"status":"needs_review",
                    "note":"Expressões derivadas de cláusulas explícitas; conferir escopo, ajustes, período, unidade e vigência. Não habilitam cálculo automático."})
    return {"nodes":nodes,"edges":edges,"unresolved_relationships":unresolved,"indicator_requirements":req,
            "warnings":["Modelo conceitual candidato; não gera chaves ou cardinalidades sem dados.",
                        "Coocorrências foram excluídas dos requisitos. Somente relações explícitas e cláusulas de cálculo reconhecidas são candidatas.",
                        "Ausência de candidatos não significa ausência de requisitos; fórmulas não reconhecidas precisam de interpretação adicional."]}

def compare(graph,fields):
    result=[]
    for item in graph["indicator_requirements"]:
        inputs=[]
        for i in item["inputs"]:
            matches=[]
            for f in fields:
                s=score(f["original_name"],i["name"])
                d=f.get("domain_semantics") or {}
                # Partial matches (e.g. receita corrente vs receita corrente líquida) are not availability.
                if s>=85 and (d.get("role") or f.get("semantic_role_candidate"))=="measure":
                    matches.append({"name":f["original_name"],"sheet":f["sheet"],"score":s})
            inputs.append({**i,"fields":sorted(matches,key=lambda m:-m["score"])[:5],
                           "availability":"candidate_match" if matches else "not_matched"})
        result.append({**item,"inputs":inputs})
    return result

def self_test():
    class Tests(unittest.TestCase):
        def rec(self,id,name,kind,quote,**extra):
            return {"id":id,"name":name,"kind":kind,"quote":quote,"status":"candidate","engine":"fixture",
                    "evidence":{"document_id":"d","sha256":"a"*64,"title":"Teste","page":1},**extra}
        def page(self,text):
            return {"document_id":"d","sha256":"a"*64,"title":"Teste","page":75,"text":text}
        def test_empty(self):
            self.assertEqual(build([])["nodes"],[])
        def test_cooccurrence_not_formula(self):
            q="A Liquidez Relativa e a Disponibilidade de caixa são mencionadas."
            g=build([self.rec("1","Liquidez Relativa","indicator",q),self.rec("2","Disponibilidade de caixa","measure",q)],[self.page(q)])
            self.assertEqual(g["indicator_requirements"][0]["inputs"],[])
        def test_separate_indicators_and_new_operands(self):
            q="O primeiro indicador (Endividamento - DC) resulta da divisão entre Dívida Consolidada Bruta e Receita Corrente Líquida. O segundo indicador (Poupança Corrente - PC) deriva da divisão entre Despesas Correntes e Receitas Correntes Ajustadas. O terceiro indicador (Liquidez Relativa - LR) decorre da diferença entre Disponibilidade de Caixa Bruta e Obrigações Financeiras, dividida pela Receita Corrente Líquida."
            records=[self.rec(str(i),n,"indicator",q) for i,n in enumerate(["Endividamento","Poupança Corrente","Liquidez Relativa"])]
            g=build(records,[self.page(q)])
            req={r["indicator"]:r for r in g["indicator_requirements"]}
            self.assertEqual({x["name"] for x in req["Poupança Corrente"]["inputs"]},{"Despesas Correntes","Receitas Correntes Ajustadas"})
            self.assertEqual(len(req["Liquidez Relativa"]["inputs"]),3)
            self.assertEqual(len(g["edges"]),7)
            self.assertEqual(req["Liquidez Relativa"]["formula_candidates"][0]["operation"],"difference_ratio")
            self.assertEqual(req["Endividamento"]["formula_candidates"][0]["evidence"]["page"],75)
        def test_graph(self):
            q="Município possui órgão público."
            g=build([self.rec("a","Município","entity",q),self.rec("b","órgão público","entity",q),
                     self.rec("c","Vínculo","relationship",q,source="Município",predicate="possui",target="órgão público")])
            self.assertEqual(len(g["edges"]),1)
            self.assertEqual(g["edges"][0]["cardinality"],"unknown")
        def test_no_fabricated_endpoint(self):
            g=build([self.rec("a","Município","entity","Município existe."),
                     self.rec("b","Vínculo","relationship","Município existe.",source="Município",predicate="possui",target="Banco")])
            self.assertEqual(len(g["edges"]),0)
            self.assertEqual(len(g["unresolved_relationships"]),1)
        def test_cleanup(self):
            g=build([self.rec("1","Município","dimension","Município."),self.rec("2","Municípios","dimension","Municípios."),
                self.rec("3","ref","indicator","ref"),self.rec("4","cal de Estados e Municípios","dimension","cal de Estados e Municípios"),
                self.rec("5","Cláusula de garantia","concept","CAPAG é avaliada.")])
            self.assertEqual(len(g["nodes"]),1)
        def test_compare(self):
            q="O indicador (Liquidez Relativa - LR) resulta da divisão entre Valor pago e Receita Corrente Líquida."
            g=build([self.rec("1","Liquidez Relativa","indicator",q)],[self.page(q)])
            f={"original_name":"VL_PAGO","sheet":"Dados","semantic_role_candidate":"measure"}
            inputs=compare(g,[f,{**f,"original_name":"Receita Corrente"}])[0]["inputs"]
            self.assertEqual(inputs[0]["availability"],"candidate_match")
            self.assertEqual(inputs[1]["availability"],"not_matched")
        def test_truncated_or_ambiguous(self):
            q="O indicador (Liquidez Relativa - LR) resulta da divisão entre Receita e Despesa e Caixa."
            g=build([self.rec("1","Liquidez Relativa","indicator",q)],[self.page(q)])
            self.assertEqual(g["indicator_requirements"][0]["inputs"],[])
    return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1

if __name__=="__main__":raise SystemExit(self_test())
