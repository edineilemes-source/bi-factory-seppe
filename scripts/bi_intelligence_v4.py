"""Independent semantic review of literal propositions; experimental, not approval.
Conceptual identity and analytic use are separate questions. No domain dictionary.
"""
import json
import re
from bi_intelligence_lab import KINDS,REF,TEXT,normalize,string,schema_obj
from bi_intelligence_v2 import ask,model_for,passages,payload,evidence,contains
from bi_intelligence_v3 import assemble,KIND,MODALITY

VERSION="proposition-review-v4"
# The first pass has no analytic classification. The second receives source
# evidence and proposition IDs, not a prior model's guessed types.
TRIPLE=schema_obj({"subject":TEXT,"predicate":TEXT,"object":TEXT,"ref":REF})
MENTION=schema_obj({"name":TEXT,"ref":REF})
EXTRACT=schema_obj({"propositions":{"type":"array","items":TRIPLE,"maxItems":24},
                    "isolated":{"type":"array","items":MENTION,"maxItems":12}})
REVIEW=schema_obj({"propositions":{"type":"array","maxItems":24,"items":schema_obj({
    "id":REF,"direction":{"type":"string","enum":["as_written","reverse","uncertain"]},
    "source_kind":KIND,"target_kind":KIND,"modality":MODALITY})},
    "isolated":{"type":"array","maxItems":12,"items":schema_obj({"id":REF,"kind":KIND})}})

def check_list(result,key,limit):
    if not isinstance(result,dict) or not isinstance(result.get(key),list) or len(result[key])>limit:
        raise ValueError("Resposta fora do contrato: "+key)
    return result[key]

def label(s):
    # Remove only a leading definite article from a multiword noun phrase.
    # Keep the source mention and its literal evidence in the audit.
    s=string(s,100)
    return re.sub(r"(?i)^(?:o|a|os|as)\s+(?=\S)", "",s,count=1)

def review_items(raw,parts):
    if not isinstance(raw,dict) or set(raw)!={"propositions","isolated"}:raise ValueError("Contrato de extração inválido.")
    out={"propositions":[],"isolated":[]}
    for k,limit,fields in (("propositions",24,("subject","predicate","object","ref")),("isolated",12,("name","ref"))):
        for p in check_list(raw,k,limit):
            if not isinstance(p,dict) or set(p)!=set(fields):raise ValueError("Menção fora do contrato.")
            ev=evidence(parts,p["ref"])
            for name in fields:
                if name=="ref":continue
                value=string(p[name],100)
                if not contains(value,ev["quote"]):raise ValueError("Menção sem evidência literal.")
            out[k].append({"id":len(out[k])+1,**p})
    if not out["propositions"] and not out["isolated"]:
        raise ValueError("Extração vazia; não comprova ausência de elementos.")
    return out

def reviewed(items,raw,parts):
    if not isinstance(raw,dict) or set(raw)!={"propositions","isolated"}:raise ValueError("Contrato de revisão inválido.")
    out={"propositions":[],"isolated":[]}
    for k,limit,fields in (("propositions",24,("id","direction","source_kind","target_kind","modality")),("isolated",12,("id","kind"))):
        source={p["id"]:p for p in items[k]};seen=set()
        for q in check_list(raw,k,limit):
            if not isinstance(q,dict) or set(q)!=set(fields):raise ValueError("Revisão fora do contrato.")
            i=q["id"]
            if type(i) is not int or i not in source or i in seen:raise ValueError("ID de revisão inválido ou repetido.")
            seen.add(i);p=source[i];ev=evidence(parts,p["ref"])
            if k=="isolated":
                if q["kind"] not in KINDS:raise ValueError("Tipo inválido.")
                out[k].append({"name":label(p["name"]),"kind":q["kind"],"ref":p["ref"]})
                continue
            direction=q["direction"];mode=q["modality"]
            if direction not in ("as_written","reverse") or mode not in MODALITY["enum"]:
                raise ValueError("Direção ou modalidade indeterminada.")
            if q["source_kind"] not in KINDS or q["target_kind"] not in KINDS:raise ValueError("Tipo inválido.")
            a,b=(p["subject"],p["object"]) if direction=="as_written" else (p["object"],p["subject"])
            # A literal negative predicate cannot become an affirmative edge.
            # This conservative check is not a general negation parser.
            if "nao" in normalize(p["predicate"]).split() and mode=="asserted":
                raise ValueError("Revisão contradiz negação explícita.")
            out[k].append({"subject":label(a),"subject_kind":q["source_kind"],"predicate":p["predicate"],
                "object":label(b),"object_kind":q["target_kind"],"modality":mode,"ref":p["ref"]})
        if seen!=set(source):raise ValueError("Revisão incompleta; não descarte proposições silenciosamente.")
    return out

def extract(memory,model,sid):
    source=memory.source(sid)
    if not source:raise ValueError("Fonte ativa não encontrada.")
    if len(source["text"])>2000:raise ValueError("Fonte acima do limite de 2.000 caracteres.")
    parts=passages([source]);data=payload(parts)
    raw=model("Extraia as relações explícitas da passagem como triplas sujeito, expressão verbal, objeto. "
        "Use nomes literais sem artigo inicial, e verbo ou expressão literal da passagem. "
        "Cada atributo enumerado tem sua própria tripla com o objeto que o possui. "
        "Mantenha a negação no predicado quando explícita. Não atribua tipos semânticos nesta etapa. "
        "Em isolated, liste somente elementos expressos sem relação explícita. "
        "Não infira relações por coocorrência. ref é o número da passagem. "
        "Exemplo de formato: 'A Máquina possui potência e fabricante.' -> duas triplas, "
        "Máquina/possui/potência e Máquina/possui/fabricante. "
        "Para relações passivas, pode manter a ordem textual, que será revisada.\n"+
        json.dumps(data,ensure_ascii=False),EXTRACT,850)
    items=review_items(raw,parts)
    audit=model("Revise cada proposição numerada de acordo com a passagem, sem omitir ou criar IDs. "
        "direction=as_written se subject é agente ou possuidor; reverse se object é agente ou possuidor; "
        "uncertain se não for possível decidir. Em voz passiva o agente semântico atua sobre o paciente: "
        "'O envelope é lacrado pela funcionária' implica funcionária -> envelope, não o inverso. "
        "source_kind e target_kind descrevem as pontas APÓS a direção revisada. "
        "entity: objeto de negócio identificável, inclusive um registro de transação que possa ter campos e vínculos. "
        "event: ocorrência enquanto acontecimento, não o registro que a representa. "
        "attribute: característica descritiva, identificador, texto, categoria ou data. "
        "measure: magnitude física, monetária, contagem ou grandeza quantitativa observável, "
        "mesmo quando descrita como algo que um objeto possui. "
        "Por exemplo, comprimento e custo são medidas; matrícula, cor e data de fabricação são atributos. "
        "Não conclua que toda característica possuída é attribute. Measure não implica permissão de soma. "
        "concept: conceito; fact: observação analítica; dimension: eixo de análise; indicator: cálculo definido; rule: regra. "
        "modality: asserted, negated, conditional, uncertain, obligation, conforme o enunciado. "
        "Uma proibição ou condição não é ocorrência afirmativa. "
        "Para isolated, classifique cada ID. Se houver dúvida de direção, marque uncertain. "
        "Não invente relações, cálculos ou cardinalidades.\n"+
        json.dumps({"passagens":data,"candidatos":items},ensure_ascii=False),REVIEW,1000)
    final=reviewed(items,audit,parts)
    return assemble(memory,model,parts,final,engine=VERSION,audit={"extraction":items,"review":audit,
        "note":"Revisão por outra chamada do mesmo modelo; não é validação independente por humano."})
