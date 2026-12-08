"""V6 experimental: separate semantic relations from consistent concept typing.
No production integration, automatic approval, or test-specific vocabulary.
"""
import json
from bi_intelligence_lab import KINDS, REF, TEXT, normalize, string, schema_obj
from bi_intelligence_v2 import ask, model_for, passages, payload, evidence, contains
from bi_intelligence_v3 import assemble, MODALITY
from bi_intelligence_v4 import label, check_list

VERSION = "relation-first-consistent-types-v6"
REL = schema_obj({"subject": TEXT, "predicate": TEXT, "object": TEXT,
                  "modality": MODALITY, "ref": REF})
MENTION = schema_obj({"name": TEXT, "ref": REF})
EXTRACT = schema_obj({"propositions": {"type": "array", "maxItems": 24, "items": REL},
                      "isolated": {"type": "array", "maxItems": 12, "items": MENTION}})
TYPES = schema_obj({"types": {"type": "array", "maxItems": 60,
    "items": schema_obj({"id": REF, "kind": {"type": "string", "enum": list(KINDS)+["ambiguous"]}})}})

def extract(memory, model, sid):
    source = memory.source(sid)
    if not source:
        raise ValueError("Fonte ativa não encontrada.")
    if len(source["text"]) > 2000:
        raise ValueError("Fonte acima do limite de 2.000 caracteres.")
    parts = passages([source])
    data = payload(parts)
    raw = model(
        "Extraia somente as relações explícitas, uma por objeto, mantendo cada característica enumerada. "
        "subject é o agente semântico ou possuidor; object recebe a ação ou é a característica. "
        "Na voz passiva, o agente vai em subject e o paciente em object; mantenha o predicado literal, "
        "não conjugue nem reescreva. Exemplo genérico: 'A caixa é lacrada pela operadora': "
        "operadora / é lacrada / caixa. Use termos literais, sem artigo inicial. "
        "Modalidade asserted, negated, conditional, uncertain ou obligation conforme o texto. "
        "Preserve a negação explícita no predicado. Não transforme possibilidade ou obrigação em fato. "
        "isolated é exclusivamente para menções sem vínculo explícito. Não classifique tipos nesta etapa. "
        "ref é a passagem literal, nunca invente referências.\n" + json.dumps(data, ensure_ascii=False),
        EXTRACT, 1000)
    if not isinstance(raw, dict) or set(raw) != {"propositions", "isolated"}:
        raise ValueError("Contrato de relações inválido.")
    inventory = {}
    propositions = []
    isolated = []
    def register(name, ref):
        name = label(name)
        ev = evidence(parts, ref)
        if not contains(name, ev["quote"]):
            raise ValueError("Menção sem evidência literal.")
        key = normalize(name)
        if not key:
            raise ValueError("Menção vazia.")
        item = inventory.setdefault(key, {"id": len(inventory)+1, "name": name, "refs": []})
        if ref not in item["refs"]:
            item["refs"].append(ref)
        return item["id"], name
    for p in check_list(raw, "propositions", 24):
        if not isinstance(p, dict) or set(p) != {"subject", "predicate", "object", "modality", "ref"}:
            raise ValueError("Relação fora do contrato.")
        ref = p["ref"]
        ev = evidence(parts, ref)
        a, left = register(p["subject"], ref)
        b, right = register(p["object"], ref)
        pred = string(p["predicate"], 100)
        if a == b or not contains(pred, ev["quote"]):
            raise ValueError("Relação sem evidência literal ou autorrelação.")
        mode = p["modality"]
        if mode not in MODALITY["enum"]:
            raise ValueError("Modalidade inválida.")
        # Conservative: ambiguous mixed clauses need more context; do not turn
        # an explicit negation in the same passage into an affirmed relation.
        if mode == "asserted" and "nao" in normalize(ev["quote"]).split():
            raise ValueError("Afirmação em passagem com negação exige revisão.")
        propositions.append({"a": a, "b": b, "subject": left, "object": right,
                             "predicate": pred, "modality": mode, "ref": ref})
    related = {i for p in propositions for i in (p["a"], p["b"])}
    for p in check_list(raw, "isolated", 12):
        if not isinstance(p, dict) or set(p) != {"name", "ref"}:
            raise ValueError("Menção isolada fora do contrato.")
        i, name = register(p["name"], p["ref"])
        if i not in related:
            isolated.append({"id": i, "name": name, "ref": p["ref"]})
    if not inventory or len(inventory) > 60:
        raise ValueError("Inventário vazio ou acima do limite.")
    items = list(inventory.values())
    answer = model(
        "Classifique cada ID uma única vez, usando todas as suas referências no texto. "
        "entity: objeto de negócio identificável, inclusive registro de transação; "
        "attribute: identificador ou descrição, texto, categoria ou data, mesmo se numérico; "
        "measure: grandeza quantitativa observável, física ou monetária, não identificador; "
        "event: ocorrência enquanto acontecimento; concept: conceito; fact: observação analítica; "
        "dimension: eixo analítico; indicator: cálculo definido; rule: regra. "
        "Uma característica pode ser quantitativa mesmo quando possuída por uma entidade. "
        "Exemplo: velocidade e temperatura são medidas; placa e cor são atributos. "
        "Se o mesmo nome tiver sentidos ou tipos incompatíveis, marque ambiguous. "
        "Não altere relações, não crie nem omita IDs.\n" +
        json.dumps({"passagens": data, "elementos": items}, ensure_ascii=False), TYPES, 750)
    if not isinstance(answer, dict) or set(answer) != {"types"}:
        raise ValueError("Contrato de classificação inválido.")
    kinds = {}
    valid_ids = {x["id"] for x in items}
    for x in check_list(answer, "types", 60):
        if not isinstance(x, dict) or set(x) != {"id", "kind"}:
            raise ValueError("Classificação fora do contrato.")
        i, kind = x["id"], x["kind"]
        if type(i) is not int or i not in valid_ids or i in kinds or kind not in KINDS:
            raise ValueError("Classificação ambígua, inválida ou repetida.")
        kinds[i] = kind
    if set(kinds) != valid_ids:
        raise ValueError("Classificação incompleta.")
    final = {"propositions": [
        {"subject": p["subject"], "subject_kind": kinds[p["a"]],
         "predicate": p["predicate"], "object": p["object"], "object_kind": kinds[p["b"]],
         "modality": p["modality"], "ref": p["ref"]} for p in propositions],
        "isolated": [{"name": p["name"], "kind": kinds[p["id"]], "ref": p["ref"]} for p in isolated]}
    return assemble(memory, model, parts, final, engine=VERSION,
                    audit={"extraction": raw, "inventory": items, "classification": answer,
                           "note": "Mesmo nome literal recebe um tipo no piloto; homônimos exigem revisão. Relações e tipos permanecem candidatos."})
