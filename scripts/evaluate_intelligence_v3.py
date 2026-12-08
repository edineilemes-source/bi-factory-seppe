"""Real-model evaluation: preserve the eight previous cases and add two ownership/modality gates."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import tempfile
import time
from bi_intelligence_lab import Memory,normalize
from bi_intelligence_v3 import ask,extract,model_for,VERSION
from evaluate_intelligence_lab import evaluate
from evaluate_intelligence_v2 import extended

def additional(model,extract_fn=extract):
    cases=[
        ("different_attribute_owners","O Equipamento possui código. O Local possui código."),
        ("negated_event","O Estoque não registra a Venda. A Venda possui identificador.")
    ]
    out=[]
    with tempfile.TemporaryDirectory() as temp:
        with closing(Memory(Path(temp)/"intelligence_lab.sqlite3","independent_v3")) as m:
            for name,body in cases:
                start=time.monotonic()
                try:
                    graph=extract_fn(m,model,m.teach(body,title="Documento sintético independente"))
                    if name=="different_attribute_owners":
                        attrs=[n for n in graph["elements"] if normalize(n["name"])=="codigo" and n["kind"]=="attribute"]
                        owners={n["id"]:normalize(n["name"]) for n in graph["elements"] if n["kind"]=="entity"}
                        links={(normalize(e["source"]),normalize(e["predicate"]),normalize(e["target"])) for e in graph["relations"]}
                        checks={"two_attributes":len(attrs)==2,"owners":{owners.get(n["owner_id"]) for n in attrs}=={"equipamento","local"},
                            "links":links=={("equipamento","possui","codigo"),("local","possui","codigo")}}
                    else:
                        checks={"no_positive_negation":not any(normalize(e["source"])=="estoque" and normalize(e["target"])=="venda" for e in graph["relations"]),
                            "preserved_negation":any(normalize(e["source"])=="estoque" and normalize(e["target"])=="venda" and e["modality"]=="negated" for e in graph["nonasserted"]),
                            "attribute_link":any(normalize(e["source"])=="venda" and normalize(e["target"])=="identificador" for e in graph["relations"])}
                    out.append({"case":name,"checks":checks,"passed":all(checks.values()),"seconds":round(time.monotonic()-start,2),"observed":graph})
                except Exception as e:
                    out.append({"case":name,"passed":False,"seconds":round(time.monotonic()-start,2),"error":type(e).__name__+": "+str(e)[:200]})
    return out

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",required=True);parser.add_argument("--output",type=Path)
    args=parser.parse_args();model=model_for(args.model)
    baseline=evaluate(model,ask_fn=ask,extract_fn=extract)
    print(json.dumps({"baseline":baseline},ensure_ascii=False),flush=True)
    holdout=extended(model,ask_fn=ask,extract_fn=extract)
    print(json.dumps({"holdout":holdout},ensure_ascii=False),flush=True)
    extra=additional(model)
    result={"engine":VERSION,"model":baseline["model"],"baseline":baseline["results"],"holdout":holdout,"additional":extra,
        "passed":baseline["passed"] and all(r["passed"] for r in holdout+extra),
        "scope":"synthetic real-model evaluation; no operational data; not proof of generalization"}
    data=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:args.output.write_text(data,encoding="utf-8")
    print(data,flush=True)
    return 0 if result["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
