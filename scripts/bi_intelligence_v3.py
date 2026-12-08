"""Proposition-first experiment. Text is evidence; graphs remain candidates.
No operational integration, domain dictionary or automatic semantic approval.
"""
import json
from bi_intelligence_lab import KINDS,REF,TEXT,normalize,string,schema_obj
from bi_intelligence_v2 import ask,model_for,passages,payload,evidence,contains

VERSION="proposition-first-v3"
KIND={"type":"string","enum":list(KINDS)}
MODALITY={"type":"string","enum":["asserted","negated","conditional","uncertain","obligation"]}
PROPOSITION=schema_obj({"subject":TEXT,"subject_kind":KIND,"predicate":TEXT,"object":TEXT,
    "object_kind":KIND,"modality":MODALITY,"ref":REF})
MENTION=schema_obj({"name":TEXT,"kind":KIND,"ref":REF})
SCHEMA=schema_obj({"propositions":{"type":"array","items":PROPOSITION,"maxItems":24},
    "isolated":{"type":"array","items":MENTION,"maxItems":12}})
SCOPED={"attribute","measure"}

def extract(memory,model,sid):
    source=memory.source(sid)
    if not source:raise ValueError("Fonte ativa não encontrada.")
    if len(source["text"])>2000:raise ValueError("Fonte acima do limite de 2.000 caracteres.")
    parts=passages([source])
    prompt=(
        "Extraia proposições atômicas explícitas: sujeito, verbo ou expressão de vínculo, objeto. "
        "Uma proposição por objeto: se houver uma enumeração de características, emita uma para cada característica. "
        "Sujeito é quem pratica a ação ou possui a característica; em voz passiva é o agente, não quem recebe a ação. "
        "Use nomes e predicados literais da passagem indicada por ref. Repita o mesmo nome quando reaparecer. "
        "subject_kind e object_kind: entity (objeto independente de negócio), attribute (característica, nome, código, "
        "número identificador ou data), measure (quantidade mensurável, não identificador), event (ocorrência), "
        "concept, fact (observação analisável), dimension (contexto analítico), indicator (cálculo), rule (restrição). "
        "Não transforme atributos em objetos independentes. Não deduza vínculos por coocorrência. "
        "modality: asserted para afirmação, negated para negação, conditional para hipótese ou condição, "
        "uncertain para possibilidade, obligation para obrigação ou permissão normativa. "
        "Nunca converta negação, possibilidade ou regra em ocorrência confirmada. "
        "isolated contém somente elementos explícitos que não participam de nenhuma proposição. "
        "Não invente cardinalidades, chaves ou fatos. Retorne JSON conforme o contrato.\n"+
        json.dumps(payload(parts),ensure_ascii=False))
    raw=model(prompt,SCHEMA,1200)
    return assemble(memory,model,parts,raw)

def assemble(memory,model,parts,raw,*,engine=VERSION,audit=None):
    if not isinstance(raw,dict) or set(raw)!={"propositions","isolated"}:
        raise ValueError("Contrato de proposições inválido.")
    for name,limit in (("propositions",24),("isolated",12)):
        if not isinstance(raw[name],list) or len(raw[name])>limit:
            raise ValueError("Limite de "+name)
    nodes=[];relations=[];nonasserted=[];index={};edge_index={};mentions=0
    def node(name,kind,ev,owner=None):
        nonlocal mentions
        if kind not in KINDS:raise ValueError("Tipo inválido.")
        name=string(name,100)
        if not contains(name,ev["quote"]):raise ValueError("Nome ausente da passagem.")
        mentions+=1
        # Repeated literal mentions of the same kind are not duplicate objects.
        # Distinct owners of an attribute/measure remain distinct within a document.
        signature=(normalize(name),owner if kind in SCOPED else None)
        existing=index.get(signature)
        if existing:
            if existing["kind"]!=kind:raise ValueError("Classificações conflitantes para uma menção.")
            if ev not in existing["evidences"]:existing["evidences"].append(ev)
            return existing
        result={"id":len(nodes)+1,"name":name,"kind":kind,"meaning":"Papel semântico candidato",
                "owner_id":owner if kind in SCOPED else None,"evidence":ev,"evidences":[ev]}
        nodes.append(result);index[signature]=result
        return result
    for p in raw["propositions"]:
        if not isinstance(p,dict) or set(p)!={"subject","subject_kind","predicate","object","object_kind","modality","ref"}:
            raise ValueError("Proposição fora do contrato.")
        ev=evidence(parts,p["ref"])
        a,b,pred=(string(p[k],100) for k in ("subject","object","predicate"))
        if p["subject_kind"] not in KINDS or p["object_kind"] not in KINDS:
            raise ValueError("Tipo inválido.")
        if not all(contains(x,ev["quote"]) for x in (a,b,pred)):
            raise ValueError("Proposição sem evidência literal conjunta.")
        mode=p["modality"]
        if mode not in MODALITY["enum"]:raise ValueError("Modalidade desconhecida.")
        if normalize(a)==normalize(b):raise ValueError("Autorrelação ambígua neste piloto.")
        # Keep the semantic modality as a candidate rather than asserting it as fact.
        if mode!="asserted":
            nonasserted.append({"source":a,"source_kind":p["subject_kind"],"target":b,
                "target_kind":p["object_kind"],"predicate":pred,"modality":mode,"evidence":ev})
            continue
        # A scoped field cannot stand in for an independent owner in this pilot.
        if p["subject_kind"] in SCOPED:raise ValueError("Atributo/medida como sujeito requer contexto adicional.")
        left=node(a,p["subject_kind"],ev)
        right=node(b,p["object_kind"],ev,left["id"])
        signature=(left["id"],normalize(pred),right["id"])
        if signature in edge_index:
            edge=edge_index[signature]
            if ev not in edge["evidences"]:edge["evidences"].append(ev)
            continue
        edge={"source":left["name"],"target":right["name"],"source_id":left["id"],"target_id":right["id"],
              "predicate":pred,"modality":mode,"evidence":ev,"evidences":[ev]}
        relations.append(edge);edge_index[signature]=edge
    for p in raw["isolated"]:
        if not isinstance(p,dict) or set(p)!={"name","kind","ref"}:raise ValueError("Menção inválida.")
        ev=evidence(parts,p["ref"]);name=string(p["name"],100)
        if not contains(name,ev["quote"]) or p["kind"] not in KINDS:raise ValueError("Menção inválida.")
        prior=[n for n in nodes if normalize(n["name"])==normalize(name)]
        if prior:
            if any(n["kind"]!=p["kind"] for n in prior):raise ValueError("Classificações conflitantes para uma menção.")
            # If ownership is ambiguous, do not attribute this unscoped mention
            # to either owner or fabricate another identity.
            if len(prior)==1 and ev not in prior[0]["evidences"]:prior[0]["evidences"].append(ev)
            continue
        node(name,p["kind"],ev)
    result={"status":"candidate","elements":nodes,"relations":relations,"nonasserted":nonasserted,
            "mentions_observed":mentions,"engine":engine,
            "note":"Identidade por nome literal dentro deste texto; não comprova correferência, homônimos, modalidade ou direção. Sem aprovação semântica automática."}
    if audit is not None:result["interpretation_audit"]=audit
    return {**result,"graph_id":memory.save_graph(result,getattr(model,"model","test_double"))}
