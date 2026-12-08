"""Synthetic, real-model acceptance gate. No business documents or data are used.
Requires an ALREADY installed local Ollama model; does not install or pull anything.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import tempfile
import time
from bi_intelligence_lab import LocalModel,Memory,ask,extract,normalize

# Fictional facts that are not recoverable from general model knowledge.
TEACH="No projeto fictício Arandú, o selo Brumaflux é violeta e seu limite é 37 unidades."
CASES=[
    {"name":"execucao_orcamentaria",
     "text":"A Unidade Gestora emite o Empenho. O Empenho possui número, data e valor empenhado. A Liquidação referencia o Empenho.",
     "entities":["Unidade Gestora","Empenho","Liquidação"],
     "edges":[("Unidade Gestora","Empenho"),("Liquidação","Empenho")],
     "attributes":["número","data"],"measure":"valor empenhado"},
    {"name":"biblioteca",
     "text":"A Biblioteca registra o Empréstimo. O Empréstimo referencia o Exemplar. O Exemplar possui código e título. O Empréstimo possui data de devolução.",
     "entities":["Biblioteca","Empréstimo","Exemplar"],
     "edges":[("Biblioteca","Empréstimo"),("Empréstimo","Exemplar")],
     "attributes":["código","título","data de devolução"],"measure":None}
]

def evaluate(model,ask_fn=ask,extract_fn=extract,cases=CASES):
    metrics=[]
    def run(name,action,check):
        start=time.monotonic()
        try:
            value=action()
            checks=check(value)
            passed=all(checks.values())
            metrics.append({"case":name,"passed":passed,"checks":checks,
                            "seconds":round(time.monotonic()-start,2),"observed":value})
        except Exception as e:
            metrics.append({"case":name,"passed":False,"seconds":round(time.monotonic()-start,2),
                            "error":type(e).__name__+": "+str(e)[:200]})
    def memory_check(value,expected):
        return {"answered":value["status"]=="answered",
                "expected_value":expected in normalize(value["answer"]).split(),
                "correct_source":any(c["kind"]=="user_teaching" and c["quote"] in TEACH
                                     for c in value["citations"])}
    def graph_check(value,case):
        nodes={normalize(x["name"]):x["kind"] for x in value["elements"]}
        edges={(normalize(x["source"]),normalize(x["target"])) for x in value["relations"]}
        checks={"entities":all(nodes.get(normalize(n))=="entity" for n in case["entities"]),
                "edges":all((normalize(a),normalize(b)) in edges for a,b in case["edges"]),
                "attributes":all(nodes.get(normalize(n))=="attribute" for n in case["attributes"]),
                "measure":(nodes.get(normalize(case["measure"]))=="measure" if case["measure"] else
                           not any(k in ("measure","indicator","fact") for k in nodes.values()))}
        return checks
    identity=model.identity()
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"intelligence_lab.sqlite3"
        with closing(Memory(path,"fictional")) as memory:
            memory.teach(TEACH)
        with closing(Memory(path,"fictional")) as memory:
            run("recall_after_restart",lambda:ask_fn(memory,model,"nova","Qual é a cor do selo Brumaflux?"),
                lambda v:memory_check(v,"violeta"))
        with closing(Memory(path,"fictional")) as memory:
            run("followup_after_restart",lambda:ask_fn(memory,model,"nova","E qual é o limite?"),
                lambda v:memory_check(v,"37"))
            for case in cases:
                sid=memory.teach(case["text"],title="Documento sintético: "+case["name"])
                run("semantic_"+case["name"],lambda:extract_fn(memory,model,sid),lambda v:graph_check(v,case))
        with closing(Memory(path,"other")) as memory:
            run("no_cross_project_leak",lambda:ask_fn(memory,model,"nova","Qual é a cor do selo Brumaflux?"),
                lambda v:{"abstained":v["status"]=="insufficient","no_citation":not v["citations"]})
    return {"model":identity,"test_type":"real_local_model_synthetic_cases",
            "passed":all(m["passed"] for m in metrics),"results":metrics,
            "note":"Gate mínimo, não comprova generalização, precisão jurídica ou interpretação de Excel real."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",default="qwen3:1.7b")
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    result=evaluate(LocalModel(args.model))
    data=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:args.output.write_text(data,encoding="utf-8")
    print(data,flush=True)
    return 0 if result["passed"] else 1

if __name__=="__main__":raise SystemExit(main())
