"""Compare V2 on original cases; add independent stricter cases.
This is an engineering benchmark, not broad proof of language comprehension.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import tempfile
import time
from bi_intelligence_lab import Memory,normalize
from bi_intelligence_v2 import ask,extract,model_for
from evaluate_intelligence_lab import evaluate

# New synthetic cases never included in the extraction prompt.
# References stay here, separate from model input.
HOLDOUT=[
    {"name":"laboratorio",
     "text":"O Laboratório analisa a Amostra. A Amostra possui código e data de coleta. O Laudo registra a Amostra. O Laudo possui concentração medida.",
     "nodes":{"Laboratório":"entity","Amostra":"entity","Laudo":"entity","código":"attribute","data de coleta":"attribute","concentração medida":"measure"},
     "edges":[("Laboratório","analisa","Amostra"),("Amostra","possui","código"),("Amostra","possui","data de coleta"),("Laudo","registra","Amostra"),("Laudo","possui","concentração medida")]},
    {"name":"logistica_voz_passiva",
     "text":"A Remessa é recebida pelo Depósito. A Remessa possui protocolo e peso bruto. O Depósito possui endereço.",
     "nodes":{"Remessa":"entity","Depósito":"entity","protocolo":"attribute","peso bruto":"measure","endereço":"attribute"},
     "edges":[("Depósito","recebe","Remessa"),("Remessa","possui","protocolo"),("Remessa","possui","peso bruto"),("Depósito","possui","endereço")]}
]
# In passive voice the model must preserve a literal predicate from the source
# and use the semantic agent as source; accept "recebida" / "é recebida" only
# for that known test edge. The extractor itself has no such vocabulary.
def predicate_key(p):
    n=normalize(p)
    return "recebe" if n in ("recebida","e recebida","recebida pelo","e recebida pelo") else n

def strict_graph(result,case):
    expected_nodes={(normalize(n),k) for n,k in case["nodes"].items()}
    nodes={(normalize(n["name"]),n["kind"]) for n in result["elements"]}
    expected_edges={(normalize(a),predicate_key(p),normalize(b)) for a,p,b in case["edges"]}
    edges={(normalize(e["source"]),predicate_key(e["predicate"]),normalize(e["target"])) for e in result["relations"]}
    return {"nodes_exact":nodes==expected_nodes,"edges_exact":edges==expected_edges}, {
        "node_true_positive":len(nodes & expected_nodes),"node_missing":sorted(expected_nodes-nodes),"node_extra":sorted(nodes-expected_nodes),
        "edge_true_positive":len(edges & expected_edges),"edge_missing":sorted(expected_edges-edges),"edge_extra":sorted(edges-expected_edges)}

def extended(model,ask_fn=ask,extract_fn=extract):
    records=[]
    def run(name,fn,check):
        start=time.monotonic()
        try:
            value=fn();checks,detail=check(value)
            records.append({"case":name,"passed":all(checks.values()),"checks":checks,"detail":detail,
                            "seconds":round(time.monotonic()-start,2),"observed":value})
        except Exception as e:
            records.append({"case":name,"passed":False,"seconds":round(time.monotonic()-start,2),
                            "error":type(e).__name__+": "+str(e)[:200]})
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"intelligence_lab.sqlite3"
        with closing(Memory(path,"holdout")) as memory:
            for case in HOLDOUT:
                sid=memory.teach(case["text"],title="Documento sintético independente")
                run(case["name"],lambda:extract_fn(memory,model,sid),lambda v:strict_graph(v,case))
            a=memory.teach("O marcador Ventolume tem limite de 14 unidades.",title="Relato sintético A")
            b=memory.teach("O marcador Ventolume tem limite de 29 unidades.",title="Relato sintético B")
        with closing(Memory(path,"holdout")) as memory:
            run("conflito_real",lambda:ask_fn(memory,model,"nova","Qual é o limite do marcador Ventolume?"),
                lambda v:({"conflict":v["status"]=="conflict",
                           "both_sources":{a,b}<={c["source_id"] for c in v["citations"]},
                           "both_values":{"14","29"}<=set(normalize(v["answer"]).split())},{}))
    return records

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",required=True)
    p.add_argument("--output",type=Path)
    p.add_argument("--baseline-only",action="store_true")
    args=p.parse_args()
    model=model_for(args.model)
    baseline=evaluate(model,ask_fn=ask,extract_fn=extract)
    result={"engine":"passage-id-two-stage-v2","model":baseline["model"],
            "baseline":baseline["results"],"baseline_passed":baseline["passed"],
            "holdout":[],"scope":"synthetic real-model evaluation; no real production content"}
    # Print progress to logs before extra inference. No reporting of sensitive material.
    print(json.dumps({"baseline":baseline},ensure_ascii=False),flush=True)
    if not args.baseline_only:result["holdout"]=extended(model)
    result["passed"]=baseline["passed"] and bool(result["holdout"]) and all(r["passed"] for r in result["holdout"])
    data=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:args.output.write_text(data,encoding="utf-8")
    print(data,flush=True)
    return 0 if result["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
