"""Data-first intake: theme/subject organization, source metadata and review.
No network calls, no row values in classification hints, no merging files.
"""
import unittest
from uuid import uuid4
from bi_knowledge_compiler import key

def label(value,limit=100,required=True):
    if value is None and not required:return ""
    if not isinstance(value,str):raise ValueError("Nome inválido.")
    value=value.strip()
    if len(value)>limit or (required and not key(value)) or any(ord(c)<32 for c in value):
        raise ValueError("Informe um nome válido (até "+str(limit)+" caracteres).")
    return value

def theme_subject(data):
    theme=label(data.get("theme"),80)
    subject=label(data.get("subject"),80)
    name=theme+" / "+subject
    if len(name)>100:raise ValueError("Tema e assunto juntos devem ter até 100 caracteres.")
    return theme,subject,name

def canonical_theme(reg,theme):
    return next((d["theme"] for d in reg["domains"] if d.get("theme") and not d.get("provisional") and key(d["theme"])==key(theme)),theme)

def find_subject(reg,theme,subject,name):
    for d in reg["domains"]:
        if key(d["name"])==key(name):
            if key(d.get("theme",""))==key(theme) and key(d.get("subject",""))==key(subject) and not d.get("provisional"):
                return d
            raise ValueError("Nome já usado por um domínio anterior. Selecione o assunto existente.")
    return None

def schema(profile):
    return sorted({(key(f["original_name"]),f.get("detected_type") or "") for sh in profile.get("sheets",[]) for f in sh.get("fields",[]) if key(f["original_name"])})

def metadata(profile,data):
    fields=schema(profile)
    dates=[{"sheet":sh["name"],"field":f["original_name"],"role":f.get("semantic_role_candidate")}
           for sh in profile.get("sheets",[]) for f in sh.get("fields",[])
           if f.get("semantic_role_candidate") in ("date","time_component")]
    return {"source_label":label(data.get("source_label"),100,False),
            "period_hint":label(data.get("period_hint"),60,False),
            "schema":[list(f) for f in fields],"date_fields":dates[:100],
            "sheets":len(profile.get("sheets",[])),
            "grain_status":"not_confirmed"}

def candidates(reg,source):
    a={tuple(f) for f in source.get("schema",[])}
    if len(a)<2:return []
    out=[]
    for s in reg["sources"]:
        if s["analysis_id"]==source["analysis_id"]:continue
        d=next((x for x in reg["domains"] if x["id"]==s["domain_id"]),None)
        if not d or d.get("provisional"):continue
        b={tuple(f) for f in s.get("schema",[])}
        if not b:continue
        common=len(a&b); ratio=common/len(a|b)
        if common>=2 and ratio>=.6:
            out.append({"analysis_id":s["analysis_id"],"name":s["name"],"domain_id":d["id"],
                        "subject":d["name"],"similarity":round(ratio*100),"status":"structure_candidate"})
    return sorted(out,key=lambda x:(-x["similarity"],x["name"]))[:5]

def intake(pid,data):
    import bi_knowledge_domains as d
    import bi_factory_analytics_adapter as analytics
    p,project,path=d.context(pid)
    mode=data.get("mode")
    if mode not in ("new","existing","auto"):raise ValueError("Escolha como organizar a fonte.")
    source_label=label(data.get("source_label"),100,False)
    period_hint=label(data.get("period_hint"),60,False)
    purpose=label(data.get("purpose"),500,False)
    reg=d.load(pid)
    if mode=="existing":
        dom=d.domain(reg,data.get("domain_id"))
        if dom.get("provisional"):raise ValueError("Classifique a fonte provisória antes de reutilizar seu assunto.")
        theme=dom.get("theme","");subject=dom.get("subject",dom["name"]);name=dom["name"]
    elif mode=="new":
        theme,subject,name=theme_subject(data)
        dom=find_subject(reg,theme,subject,name)
    else:
        theme="A classificar";subject="Fonte provisória "+uuid4().hex[:12];name=theme+" / "+subject
        dom=None
    # The original engine validates/retains the file. No domain is created on
    # a failed upload. The registry is re-read under lock before publishing.
    result=analytics.upload({"filename":data.get("filename"),"base64":data.get("base64"),"data":data.get("data"),
        "context":{"project_name":project["name"],"business_domain":name,"purpose":purpose}})
    meta=metadata(result["profile"],{"source_label":source_label,"period_hint":period_hint})
    with p.LOCK:
        reg=d.load(pid)
        if mode=="existing":dom=d.domain(reg,dom["id"])
        elif mode=="new":
            dom=find_subject(reg,theme,subject,name)
            if dom is None:
                dom=d.create(reg,name);dom.update(theme=canonical_theme(reg,theme),subject=subject)
        else:
            dom=d.create(reg,name);dom.update(theme=theme,subject=subject,provisional=True)
        source={"analysis_id":result["analysis_id"],"name":result["profile"]["original_name"],"domain_id":dom["id"],**meta}
        reg["sources"].append(source)
        p._write(path,reg)
    return {**result,"intake":{"source":source,"domain":dom,"suggestions":candidates(reg,source)}}

def classify(pid,data):
    import bi_knowledge_domains as d
    p,_,path=d.context(pid)
    if data.get("confirmed") is not True:raise ValueError("Confirme a classificação da fonte.")
    with p.LOCK:
        reg=d.load(pid);s=d.source_for(reg,data.get("analysis_id"))
        old=d.domain(reg,s["domain_id"])
        if not old.get("provisional"):raise ValueError("Somente uma fonte provisória pode ser classificada aqui.")
        mode=data.get("mode")
        if mode=="existing":
            dom=d.domain(reg,data.get("domain_id"))
            if dom.get("provisional"):raise ValueError("Escolha um assunto definitivo.")
        elif mode=="new":
            theme,subject,name=theme_subject(data)
            dom=find_subject(reg,theme,subject,name)
            if dom is None:
                dom=d.create(reg,name);dom.update(theme=theme,subject=subject)
        else:raise ValueError("Escolha um assunto novo ou existente.")
        s["domain_id"]=dom["id"]
        # Preserve the old domain and all its history; never move or delete semantic decisions.
        p._write(path,reg)
    return {"source":s,"domain":dom}

def review(pid,data):
    import bi_knowledge_domains as d
    import bi_domain_field_semantics as fs
    reg=d.load(pid);s=d.source_for(reg,data.get("analysis_id"))
    report=fs.inspect(pid,data)
    gaps=[{"field_id":f["field_id"],"sheet":f["sheet"],"name":f["name"],
           "technical_role":f["technical_role"],"status":"no_documentary_match"}
          for f in report["fields"] if not f["decision"] and not f["matches"]]
    return {"source":s,"domain":d.domain(reg,s["domain_id"]),"gaps":gaps,
            "fields_total":len(report["fields"]),"suggestions":candidates(reg,s),
            "note":"Ausência de correspondência documental não prova desconhecimento do conceito. Revisão e pesquisa ainda necessárias."}

def self_test():
    class Tests(unittest.TestCase):
        def test_theme(self):
            self.assertEqual(theme_subject({"theme":"Contabilidade","subject":"Despesa"}),("Contabilidade","Despesa","Contabilidade / Despesa"))
            self.assertEqual(canonical_theme({"domains":[{"theme":"Contabilidade Pública"}]},"contabilidade publica"),"Contabilidade Pública")
            with self.assertRaises(ValueError):theme_subject({"theme":"","subject":"Despesa"})
        def test_subject_identity(self):
            d={"name":"Finanças / Pagamentos","theme":"Finanças","subject":"Pagamentos"}
            reg={"domains":[d]}
            self.assertIs(find_subject(reg,"financas","pagamentos","financas / pagamentos"),d)
            self.assertIsNone(find_subject(reg,"RH","Pagamentos","RH / Pagamentos"))
        def test_structural_suggestion(self):
            reg={"domains":[{"id":"d","name":"Assunto"},{"id":"p","name":"Provisório","provisional":True}],
                 "sources":[{"analysis_id":"a","domain_id":"d","name":"a.csv","schema":[["a","number"],["b","text"]]},
                            {"analysis_id":"p","domain_id":"p","name":"p.csv","schema":[["a","number"],["b","text"]]}]}
            s={"analysis_id":"b","schema":[["a","number"],["b","text"]]}
            self.assertEqual([x["analysis_id"] for x in candidates(reg,s)],["a"])
            self.assertEqual(candidates(reg,{"analysis_id":"b","schema":[["a","number"]]}),[])
        def test_metadata_no_values(self):
            profile={"sheets":[{"name":"A","fields":[{"original_name":"Data","detected_type":"date","semantic_role_candidate":"date","sample_values":["secret"]}]}]}
            m=metadata(profile,{"source_label":"Teste","period_hint":"2025"})
            self.assertEqual(m["date_fields"],[{"sheet":"A","field":"Data","role":"date"}])
            self.assertNotIn("secret",str(m))
            self.assertEqual(m["grain_status"],"not_confirmed")
    return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1

if __name__=="__main__":raise SystemExit(self_test())
