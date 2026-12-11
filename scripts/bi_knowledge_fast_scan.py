"""Varredura lexical local, incremental e rastreável, sem inferência generativa.

Os termos são candidatos, não definições ou fórmulas verificadas. Mantém o
texto original, e a interpretação IA permanece uma etapa distinta.
"""
import re
import json
import unittest
from bi_knowledge_compiler import VERSION,digest,compile_chunk,open_store,key
from bi_knowledge_compiler_semantic import planned
from bi_knowledge_modeling_focus import contains
ENGINE="lexical-scan-v1"
MODEL="local-rules-v1"
# Vocabulário inicial de domínio, extensível; nunca cria informação sem ocorrência.
VOCAB={
"indicator":r"\b(?:capag|capacidade de pagamento|liquidez relativa|poupança corrente|endividamento)\b",
"measure":r"\b(?:receita corrente líquida|receita corrente|receitas correntes|receita orçamentária|despesa orçamentária|despesas correntes|despesa empenhada|despesa liquidada|despesa paga|valor empenhado|valor liquidado|valor pago|dívida consolidada líquida|dívida consolidada|disponibilidade de caixa(?: líquida)?|restos a pagar(?: processados| não processados)?|obrigações financeiras|saldo de caixa|receita arrecadada|despesa total com pessoal)\b",
"dimension":r"\b(?:municípios?|estados?|entes federativos?|exercícios?(?: financeiros?)?|bimestres?|quadrimestres?|fontes? de recursos|órgãos? públicos?|unidades? orçamentárias?|categorias? econômicas?)\b",
"entity":r"\b(?:Secretaria do Tesouro Nacional|Ministério da Fazenda|Poder Executivo|União)\b",
"concept":r"\b(?:empenho|liquidação da despesa|pagamento da despesa|contragarantias?|operações? de crédito|relatório de gestão fiscal|relatório resumido da execução orçamentária)\b"
}
PATTERNS={k:re.compile(v,re.I) for k,v in VOCAB.items()}

def extract(text):
    found=[];seen=set()
    for kind,pattern in PATTERNS.items():
        for m in pattern.finditer(text):
            name=m.group()
            identity=(kind,key(name))
            if identity in seen:continue
            a=max(0,m.start()-90);b=min(len(text),m.end()+110)
            quote=text[a:b].strip()
            if len(quote)<12 or not contains(quote,name):continue
            found.append((m.start(),{"kind":kind,"name":name,"quote":quote}))
            seen.add(identity)
    return [r for _,r in sorted(found,key=lambda x:x[0])[:5]]

def jobs(docs,index):
    return [(digest(json.dumps([VERSION,doc["id"],doc["sha256"],page,offset,digest(text),MODEL,ENGINE])),
             doc,page,offset,text) for _,doc,page,offset,text in planned(docs,index)]

def counts(db,queue):
    ids={j[0] for j in queue}
    done={r[0] for r in db.execute("SELECT id FROM compiled_chunks WHERE engine=?",(ENGINE,))}
    return len(ids&done),len(ids)

def scan(db,queue,cancel,notify,*,reprocess=False):
    done={r[0] for r in db.execute("SELECT id FROM compiled_chunks WHERE engine=?",(ENGINE,))}
    if reprocess:done=set()
    total=len(queue);processed=sum(j[0] in done for j in queue)
    notify(processed,total)
    for cid,doc,page,offset,text in queue:
        if cancel():break
        if cid in done:continue
        compile_chunk(db,doc,page,offset,text,MODEL,extract,ENGINE,reprocess=reprocess)
        processed+=1
        if processed%25==0:notify(processed,total)
    notify(processed,total)
    return processed,total

def self_test():
    class Tests(unittest.TestCase):
        def test_grounded(self):
            t="A Receita Corrente Líquida do Município é usada para avaliar a CAPAG."
            r=extract(t)
            self.assertTrue(any(x["kind"]=="measure" for x in r))
            self.assertTrue(any(x["kind"]=="indicator" for x in r))
            self.assertTrue(all(x["quote"] in t and x["name"] in x["quote"] for x in r))
        def test_empty(self):
            self.assertEqual(extract("Texto sem termos do vocabulário."),[])
        def test_no_fake_formula(self):
            self.assertFalse(any("formula" in r for r in extract("A CAPAG é objeto de análise.")))
        def test_scan_resume(self):
            db=open_store(":memory:")
            doc={"id":"d","sha256":"a"*64,"title":"Teste"}
            idx={"d":{"sha256":"a"*64,"pages":[{"page":1,"text":"A Receita Corrente Líquida do Município é utilizada. "*20}]}}
            q=jobs([doc],idx)
            try:
                self.assertEqual(scan(db,q,lambda:False,lambda *_:None),(len(q),len(q)))
                self.assertEqual(scan(db,q,lambda:False,lambda *_:None),(len(q),len(q)))
                self.assertEqual(counts(db,q),(len(q),len(q)))
            finally:db.close()
        def test_pause(self):
            db=open_store(":memory:")
            try:
                self.assertEqual(scan(db,[],lambda:True,lambda *_:None),(0,0))
            finally:db.close()
    return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1

if __name__=="__main__":raise SystemExit(self_test())
