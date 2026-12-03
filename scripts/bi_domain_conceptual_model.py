"""Modelo conceitual documental e levantamento de requisitos, sem inventar fatos.
Conserva a proveniência; coocorrência não constitui dependência comprovada.
"""
import re
import unittest
from collections import defaultdict
from bi_knowledge_compiler import key,digest
from bi_knowledge_modeling_focus import view,normname
from bi_domain_field_semantics import score

def node_id(kind,name):
    return digest(kind+"|"+normname(name))[:24]

def literal(text,term):
    k=key(term)
    return bool(k and re.search(r"(?<!\w)"+re.escape(k)+r"(?!\w)",key(text)))

def reference(r):
    return {"id":r["id"],"title":r["evidence"]["title"],"page":r["evidence"]["page"],
            "document_id":r["evidence"]["document_id"],"sha256":r["evidence"]["sha256"],
            "quote":r.get("quote",""),"status":r["status"]}

def build(records):
    records=[r for r in records if r["status"]!="rejected"]
    groups=view(records)
    nodes=[]; lookup=defaultdict(list); edges=[]; unresolved=[]; req=[]
    allowed={"entity","concept","indicator","measure","dimension","fact","fact_to_review","rule"}
    for g in groups:
        kind=g["categoria_sugerida"]
        if kind not in allowed:continue
        n={"id":node_id(kind,g["chave"]),"name":g["nomes"][0],"kind":kind,
           "aliases":g["nomes"],"evidence":g["evidencias"][:3],"evidence_count":len(g["evidencias"]),
           "status":"candidate"}
        nodes.append(n)
        for alias in n["aliases"]:
            k=normname(alias)
            if n["id"] not in lookup[k]:lookup[k].append(n["id"])
    byid={n["id"]:n for n in nodes}
    seen=set()
    for r in records:
        if r["kind"]!="relationship":continue
        a,b=lookup.get(normname(r.get("source","")),[]),lookup.get(normname(r.get("target","")),[])
        if len(a)!=1 or len(b)!=1 or a==b or not all(literal(r.get("quote",""),r.get(f,"")) for f in ("source","target")):
            unresolved.append({"name":r["name"],"source":r.get("source",""),"target":r.get("target",""),
                               "reason":"extremidades ausentes, ambíguas ou sem evidência literal", "evidence":reference(r)})
            continue
        ident=(a[0],b[0],key(r.get("predicate","")))
        if ident in seen:continue
        seen.add(ident)
        edges.append({"from":a[0],"to":b[0],"label":r.get("predicate",""),"status":"candidate",
                      "evidence":reference(r),"cardinality":"unknown"})
    measures=[n for n in nodes if n["kind"]=="measure"]
    indicators=[n for n in nodes if n["kind"]=="indicator"]
    mentions=defaultdict(list)
    for r in records:
        q=key(r.get("quote",""))
        for n in indicators+measures:
            if any(literal(q,a) for a in n["aliases"]):mentions[n["id"]].append(r)
    for indicator in indicators:
        inputs=[]
        for measure in measures:
            links=[e for e in edges if {e["from"],e["to"]}=={indicator["id"],measure["id"]}]
            # A relationship is still a candidate, not a validated formula input.
            snippets=[]
            for r in mentions[indicator["id"]]:
                if any(literal(r.get("quote",""),n) for n in measure["aliases"]):
                    snippets.append(reference(r))
                    if len(snippets)>=2:break
            if links or snippets:
                inputs.append({"name":measure["name"],"node_id":measure["id"],
                    "status":"relationship_candidate" if links else "cooccurrence_candidate",
                    "evidence":[e["evidence"] for e in links[:2]] or snippets})
        formulas=[{"text":r["formula"],"evidence":reference(r)} for r in records
                  if r["kind"]=="indicator" and normname(r["name"])==normname(indicator["name"])
                  and r.get("formula") and " ".join(r["formula"].split()) in " ".join(r.get("quote","").split())]
        req.append({"indicator":indicator["name"],"node_id":indicator["id"],"inputs":inputs,
                    "formula_candidates":formulas[:3],"status":"needs_review",
                    "note":"Dependências candidatas; fórmula, período, unidade e regra de agregação não confirmados."})
    return {"nodes":nodes,"edges":edges,"unresolved_relationships":unresolved,"indicator_requirements":req,
            "warnings":["Modelo conceitual candidato; não gera chaves ou cardinalidades sem dados.",
                        "Coocorrência textual não demonstra que uma medida integra a fórmula do indicador.",
                        "Ausência de candidatos não significa ausência de requisitos."]}

def compare(graph,fields):
    result=[]
    for item in graph["indicator_requirements"]:
        inputs=[]
        for i in item["inputs"]:
            matches=[]
            for f in fields:
                s=score(f["original_name"],i["name"])
                d=f.get("domain_semantics") or {}
                if s and (d.get("role") or f.get("semantic_role_candidate"))=="measure":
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
        def test_empty(self):
            self.assertEqual(build([])["nodes"],[])
        def test_cooccurrence_not_formula(self):
            q="A Liquidez Relativa e a Disponibilidade de caixa são mencionadas."
            g=build([self.rec("1","Liquidez Relativa","indicator",q),self.rec("2","Disponibilidade de caixa","measure",q)])
            self.assertEqual(g["indicator_requirements"][0]["inputs"][0]["status"],"cooccurrence_candidate")
            self.assertEqual(g["indicator_requirements"][0]["formula_candidates"],[])
        def test_no_unrelated(self):
            g=build([self.rec("1","CAPAG","indicator","A CAPAG é analisada."),
                     self.rec("2","Valor pago","measure","O valor pago é registrado.")])
            self.assertEqual(g["indicator_requirements"][0]["inputs"],[])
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
        def test_compare(self):
            q="Liquidez relativa e valor pago."
            g=build([self.rec("1","Liquidez Relativa","indicator",q),self.rec("2","Valor pago","measure",q)])
            f={"original_name":"VL_PAGO","sheet":"Dados","semantic_role_candidate":"measure"}
            self.assertEqual(compare(g,[f])[0]["inputs"][0]["availability"],"candidate_match")
            self.assertEqual(compare(g,[{**f,"semantic_role_candidate":"identifier"}])[0]["inputs"][0]["availability"],"not_matched")
    return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1

if __name__=="__main__":raise SystemExit(self_test())
