"""Same ten reference cases, plus two independent semantic cases."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import tempfile
import time
from bi_intelligence_lab import Memory
from bi_intelligence_v4 import ask,extract,model_for,VERSION
from evaluate_intelligence_lab import evaluate
from evaluate_intelligence_v2 import extended,strict_graph
from evaluate_intelligence_v3 import additional

NEW=[
 {"name":"energia","text":"A Turbina alimenta o Gerador. O Gerador possui tensão nominal e número de série. O Gerador abastece a Rede.",
  "nodes":{"Turbina":"entity","Gerador":"entity","tensão nominal":"measure","número de série":"attribute","Rede":"entity"},
  "edges":[("Turbina","alimenta","Gerador"),("Gerador","possui","tensão nominal"),("Gerador","possui","número de série"),("Gerador","abastece","Rede")]},
 {"name":"agricultura","text":"O Produtor cultiva o Talhão. O Talhão possui área cultivada e localização. O Técnico vistoria o Talhão.",
  "nodes":{"Produtor":"entity","Talhão":"entity","área cultivada":"measure","localização":"attribute","Técnico":"entity"},
  "edges":[("Produtor","cultiva","Talhão"),("Talhão","possui","área cultivada"),("Talhão","possui","localização"),("Técnico","vistoria","Talhão")]}
]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model",required=True);p.add_argument("--output",type=Path)
    args=p.parse_args();model=model_for(args.model)
    baseline=evaluate(model,ask_fn=ask,extract_fn=extract)
    print(json.dumps({"baseline":baseline},ensure_ascii=False),flush=True)
    holdout=extended(model,ask_fn=ask,extract_fn=extract)
    print(json.dumps({"holdout":holdout},ensure_ascii=False),flush=True)
    extra=additional(model,extract_fn=extract)
    print(json.dumps({"additional":extra},ensure_ascii=False),flush=True)
    independent=[]
    with tempfile.TemporaryDirectory() as tmp:
        with closing(Memory(Path(tmp)/"intelligence_lab.sqlite3","v4_new")) as m:
            for c in NEW:
                start=time.monotonic()
                try:
                    g=extract(m,model,m.teach(c["text"],title="Fonte sintética"))
                    checks,detail=strict_graph(g,c)
                    independent.append({"case":c["name"],"passed":all(checks.values()),"checks":checks,"detail":detail,"observed":g,"seconds":round(time.monotonic()-start,2)})
                except Exception as e:
                    independent.append({"case":c["name"],"passed":False,"error":str(e)[:200],"seconds":round(time.monotonic()-start,2)})
    result={"engine":VERSION,"model":baseline["model"],"baseline":baseline["results"],"holdout":holdout,"additional":extra,"independent":independent,
        "passed":baseline["passed"] and all(x["passed"] for x in holdout+extra+independent),
        "scope":"synthetic model evaluation; not proof of broad comprehension"}
    data=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:args.output.write_text(data,encoding="utf-8")
    print(data,flush=True)
    return 0 if result["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
