"""Integration regression: project/domain binding with the actual legacy CSV profiler."""
import base64
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import bi_factory_projects as projects
import bi_factory_analytics_adapter as analytics
import bi_knowledge_domains as domains
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

class DomainIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        db=root/"storage"/"bi_factory.sqlite3"
        db.parent.mkdir()
        path=root/"projects"
        for obj,name,value in ((projects,"ROOT",root),(projects,"DIR",path),(projects,"REGISTRY",path/"projects.json"),
                               (analytics,"DATABASE",db),(analytics,"RAW_DIRECTORY",root/"uploads")):
            p=patch.object(obj,name,value);p.start();self.addCleanup(p.stop)
        self.pid=projects.LEGACY_ID
        self.capag=domains.save_action(self.pid,{"name":"CAPAG"},"create")["id"]
        self.payroll=domains.save_action(self.pid,{"name":"Folha"},"create")["id"]
        self.csv=base64.b64encode(b"Matricula,Competencia,Valor\n001,202601,1300.50\n002,202601,2000.50\n").decode()
    def test_profile_and_scope(self):
        result=domains.upload(self.pid,{"domain_id":self.payroll,"filename":"folha.csv","base64":self.csv})
        aid=result["analysis_id"]
        self.assertEqual(domains.snapshot(self.pid,aid)["profile"]["summary"]["total_columns"],3)
        self.assertEqual(domains.listing(self.pid)["sources"][0]["domain_id"],self.payroll)
        with self.assertRaises(ValueError):domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":self.capag,"analysis_id":aid})
        draft=domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":self.payroll,"analysis_id":aid})
        self.assertEqual(draft["domain_id"],self.payroll)
        self.assertTrue(draft["tables"])
        self.assertTrue((projects.DIR/self.pid/"domain-model-drafts"/(draft["id"]+".json")).is_file())
        other=projects.create({"name":"Outro projeto","theme":"Teste"})["id"]
        with self.assertRaises(ValueError):domains.snapshot(other,aid)
    def test_existing_analysis_adopt(self):
        result=analytics.upload({"filename":"legado.csv","base64":self.csv,
            "context":{"project_name":projects.get(self.pid)["name"],"business_domain":"Folha"}})
        aid=result["analysis_id"]
        self.assertIn(aid,[x["analysis_id"] for x in domains.legacy_candidates(self.pid)])
        with self.assertRaises(ValueError):domains.save_action(self.pid,{"domain_id":self.payroll,"analysis_id":aid},"adopt")
        domains.save_action(self.pid,{"domain_id":self.payroll,"analysis_id":aid,"confirmed":True},"adopt")
        self.assertNotIn(aid,[x["analysis_id"] for x in domains.legacy_candidates(self.pid)])
        self.assertEqual(domains.snapshot(self.pid,aid)["profile"]["original_name"],"legado.csv")
    def test_no_spurious_knowledge(self):
        draft=domains.model(self.pid,{"origin":"knowledge","domain_id":self.capag,"mode":"dimensional"})
        self.assertEqual(draft["items"],[])

    def test_field_memory_reused_and_scoped(self):
        import bi_domain_field_semantics as fs
        payload={"domain_id":self.payroll,"filename":"folha.csv","base64":self.csv}
        a=domains.upload(self.pid,payload)["analysis_id"]
        inspected=fs.inspect(self.pid,{"analysis_id":a})
        field=next(f for f in inspected["fields"] if f["name"]=="Valor")
        self.assertIn("measure",field["roles"])
        fs.decide(self.pid,{"analysis_id":a,"field_id":field["field_id"],"role":"measure",
                            "meaning":"Valor da rubrica, sujeito à validação do grão.","confirmed":True})
        restored=next(f for f in fs.inspect(self.pid,{"analysis_id":a})["fields"] if f["name"]=="Valor")
        self.assertEqual(restored["decision"]["role"],"measure")
        draft=domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":self.payroll,"analysis_id":a})
        self.assertTrue(any(f["domain_semantics"] for t in draft["tables"] for f in t["fields"] if f["name"]=="Valor"))
        b=domains.upload(self.pid,{**payload,"domain_id":self.capag,"filename":"outra.csv"})["analysis_id"]
        self.assertFalse(any(f["decision"] for f in fs.inspect(self.pid,{"analysis_id":b})["fields"]))

    def test_conceptual_graph_and_requirements(self):
        from unittest.mock import patch
        q="Liquidez relativa e disponibilidade de caixa são mencionadas."
        def record(rid,name,kind):
            return {"id":rid,"name":name,"kind":kind,"quote":q,"engine":"fixture",
                    "status":"candidate","evidence":{"document_id":"d","sha256":"a"*64,"title":"Teste","page":1}}
        rows=[record("i","Liquidez Relativa","indicator"),record("m","Disponibilidade de caixa","measure")]
        with patch.object(domains,"records_for",return_value=rows):
            draft=domains.model(self.pid,{"origin":"knowledge","domain_id":self.capag,"mode":"dimensional"})
            self.assertEqual(len(draft["graph"]["nodes"]),2)
            item=draft["graph"]["indicator_requirements"][0]
            self.assertEqual(item["inputs"],[])
            self.assertEqual(item["formula_candidates"],[])
            self.assertTrue((projects.DIR/self.pid/"domain-model-drafts"/(draft["id"]+".json")).is_file())

    def test_original_engines_prepare_grain_dimensional_star(self):
        import bi_domain_pipeline as pipe
        import bi_domain_field_semantics as fs
        content=("Matricula,Valor\n"+"".join(f"M{i:03d},{100+i}.50\n" for i in range(1,21))).encode()
        a=domains.upload(self.pid,{"domain_id":self.payroll,"filename":"modelo.csv","base64":base64.b64encode(content).decode()})["analysis_id"]
        payload={"analysis_id":a}
        fields=fs.inspect(self.pid,payload)["fields"]
        for field in fields:
            role="identifier" if field["name"]=="Matricula" else "measure"
            fs.decide(self.pid,{**payload,"field_id":field["field_id"],"role":role,"meaning":field["name"],"confirmed":True})
        self.assertEqual(pipe.execute(self.pid,payload,"pipeline-status")["status"],"not_started")
        with self.assertRaises(ValueError):pipe.execute(self.pid,payload,"star")
        state=pipe.execute(self.pid,payload,"prepare")
        self.assertEqual(state["prepared"]["rows"],20)
        self.assertEqual(state["prepared"]["domain_decisions"],2)
        self.assertNotEqual(state["prepared"]["status"],"BLOCKED")
        state=pipe.execute(self.pid,payload,"grain")
        g=next(x for x in state["grain"]["grain_candidates"] if x["distinct_count"]==20 and x["complete_row_count"]==20)
        confirmation={**payload,"report_id":state["grain"]["grain_discovery_report_id"],"candidate_id":g["candidate_id"],"description":"Uma ocorrência por matrícula","confirmed":True}
        with self.assertRaises(ValueError):pipe.execute(self.pid,{**confirmation,"confirmed":False},"confirm-grain")
        state=pipe.execute(self.pid,confirmation,"confirm-grain")
        self.assertEqual(state["status"],"grain_confirmed")
        state=pipe.execute(self.pid,payload,"dimensional")
        self.assertTrue(state["dimensional"]["fact_candidates"])
        self.assertTrue(state["dimensional"]["measure_candidates"])
        state=pipe.execute(self.pid,{**payload,"report_id":state["dimensional"]["report_id"],"confirmed":True},"star")
        self.assertTrue(state["star"]["contract"]["fact_tables"])
        self.assertEqual(pipe.execute(self.pid,payload,"pipeline-status")["status"],"star_candidate")
        self.assertEqual((analytics.RAW_DIRECTORY/a/"modelo.csv").read_bytes(),content)
        field=next(f for f in fields if f["name"]=="Valor")
        fs.decide(self.pid,{**payload,"field_id":field["field_id"],"role":"measure","meaning":"Valor revisado","confirmed":True})
        self.assertEqual(pipe.execute(self.pid,payload,"pipeline-status")["status"],"stale")
        other=projects.create({"name":"Outro projeto","theme":"Teste"})["id"]
        with self.assertRaises(ValueError):pipe.execute(other,payload,"pipeline-status")

    def test_pipeline_refuses_changed_original(self):
        import bi_domain_pipeline as pipe
        a=domains.upload(self.pid,{"domain_id":self.payroll,"filename":"folha.csv","base64":self.csv})["analysis_id"]
        (analytics.RAW_DIRECTORY/a/"folha.csv").write_bytes(b"Matricula,Valor\n999,1\n")
        with self.assertRaisesRegex(ValueError,"Original alterado"):
            pipe.execute(self.pid,{"analysis_id":a},"prepare")

    def test_data_first_intake_reuse_and_classification(self):
        import bi_data_intake as intake
        payload={"mode":"new","theme":"Contabilidade Pública","subject":"Execução da despesa","source_label":"Empenhos","period_hint":"2025","filename":"empenhos-2025.csv","base64":self.csv}
        a=intake.intake(self.pid,payload)
        did=a["intake"]["domain"]["id"]
        self.assertEqual(a["intake"]["domain"]["theme"],"Contabilidade Pública")
        self.assertEqual(a["intake"]["source"]["period_hint"],"2025")
        self.assertEqual(a["intake"]["source"]["source_label"],"Empenhos")
        self.assertEqual((analytics.RAW_DIRECTORY/a["analysis_id"]/"empenhos-2025.csv").read_bytes(),base64.b64decode(self.csv))
        b=intake.intake(self.pid,{**payload,"filename":"empenhos-2026.csv","period_hint":"2026"})
        self.assertEqual(b["intake"]["domain"]["id"],did)
        self.assertEqual(b["intake"]["suggestions"][0]["similarity"],100)
        self.assertEqual(len([x for x in domains.load(self.pid)["domains"] if x.get("theme")=="Contabilidade Pública"]),1)
        c=intake.intake(self.pid,{**payload,"mode":"auto","filename":"sem-assunto.csv"})
        self.assertTrue(c["intake"]["domain"]["provisional"])
        self.assertNotEqual(c["intake"]["domain"]["id"],did)
        aid=c["analysis_id"]
        review=intake.review(self.pid,{"analysis_id":aid})
        self.assertEqual(review["fields_total"],3)
        self.assertEqual(len(review["gaps"]),3)
        self.assertTrue(review["suggestions"])
        with self.assertRaises(ValueError):domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":c["intake"]["domain"]["id"],"analysis_id":aid})
        with self.assertRaises(ValueError):intake.classify(self.pid,{"analysis_id":aid,"mode":"existing","domain_id":did})
        intake.classify(self.pid,{"analysis_id":aid,"mode":"existing","domain_id":did,"confirmed":True})
        self.assertEqual(domains.source_for(domains.load(self.pid),aid)["domain_id"],did)
        self.assertEqual(domains.domain(domains.load(self.pid),self.capag)["name"],"CAPAG")
        self.assertTrue(domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":did,"analysis_id":aid})["tables"])
        other=projects.create({"name":"Outro projeto","theme":"Teste"})["id"]
        with self.assertRaises(ValueError):intake.review(other,{"analysis_id":aid})

    def test_invalid_intake_does_not_create_domain(self):
        import bi_data_intake as intake
        before=domains.load(self.pid)
        with self.assertRaises(ValueError):
            intake.intake(self.pid,{"mode":"new","theme":"Tema","subject":"Novo","filename":"erro.exe","base64":self.csv})
        self.assertEqual(domains.load(self.pid),before)

    def test_temporal_matrix_normalization_preserves_original(self):
        import io,zipfile
        from xml.sax.saxutils import escape
        import bi_structural_intake as structural
        # Minimal standards-compliant XLSX using stdlib; no production data.
        rows=[["","","Ano",2022,2022,2023],["Grupo","Classificação","Mês","jan","fev","jan"],
              ["","","",30,5,40],["A","","",30,5,40],["A","A1","",10,"-",15],["A","A2","",20,5,25]]
        ns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        pkg="http://schemas.openxmlformats.org/package/2006/relationships"
        xml=[]
        for i,row in enumerate(rows,1):
            cells=[]
            for j,v in enumerate(row):
                ref=chr(65+j)+str(i)
                if isinstance(v,int):cells.append(f'<c r="{ref}"><v>{v}</v></c>')
                elif v:cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(v)}</t></is></c>')
            xml.append(f'<row r="{i}">'+"".join(cells)+"</row>")
        out=io.BytesIO()
        with zipfile.ZipFile(out,"w") as z:
            z.writestr("[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
            z.writestr("_rels/.rels",f'<Relationships xmlns="{pkg}"><Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            z.writestr("xl/workbook.xml",f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets><sheet name="Dados" sheetId="1" r:id="rId1"/></sheets></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels",f'<Relationships xmlns="{pkg}"><Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
            z.writestr("xl/worksheets/sheet1.xml",f'<worksheet xmlns="{ns}"><dimension ref="A1:F6"/><sheetData>'+''.join(xml)+'</sheetData></worksheet>')
        raw=out.getvalue()
        a=domains.upload(self.pid,{"domain_id":self.payroll,"filename":"matriz.xlsx","base64":base64.b64encode(raw).decode()})["analysis_id"]
        report=structural.preview(self.pid,{"analysis_id":a})
        self.assertEqual(report["status"],"candidate",report)
        self.assertEqual(report["output_rows"],6)
        self.assertEqual(len(report["excluded"]),2)
        with self.assertRaises(ValueError):domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":self.payroll,"analysis_id":a})
        payload={"analysis_id":a,"review_token":report["review_token"],"confirmed":True}
        with self.assertRaises(ValueError):structural.normalize(self.pid,{**payload,"review_token":"invalid"})
        result=structural.normalize(self.pid,payload)
        derived=result["analysis_id"]
        self.assertNotEqual(derived,a)
        self.assertEqual(structural.normalize(self.pid,payload)["analysis_id"],derived)
        self.assertEqual((analytics.RAW_DIRECTORY/a/"matriz.xlsx").read_bytes(),raw)
        self.assertEqual(domains.source_for(domains.load(self.pid),derived)["structural_parent"],a)
        fields=result["profile"]["sheets"][0]["fields"]
        self.assertEqual([f["original_name"] for f in fields],["Grupo","Classificação","Ano","Mes","Valor","Linha_Origem","Coluna_Origem","Item_Origem","Nivel_Registro"])
        self.assertEqual([f["semantic_role_candidate"] for f in fields if f["original_name"] in ("Ano","Mes")],["time_component","time_component"])
        draft=domains.model(self.pid,{"origin":"data","mode":"dimensional","domain_id":self.payroll,"analysis_id":derived})
        self.assertEqual(draft["tables"][0]["measures"],["Valor"])
        self.assertEqual(len(draft["tables"]),3)
        self.assertEqual([f["name"] for f in draft["tables"][1]["fields"]],["Ano","Mes"])
        self.assertEqual(next(f for f in draft["tables"][0]["fields"] if f["name"]=="Linha_Origem")["role"],"technical_lineage")
        import bi_domain_pipeline as pipeline
        args={"analysis_id":derived}
        state=pipeline.execute(self.pid,args,"prepare")
        self.assertEqual(state["prepared"]["rows"],6)
        state=pipeline.execute(self.pid,args,"grain")
        g=state["grain"]["grain_candidates"][0]
        self.assertEqual((g["complete_row_count"],g["distinct_count"]),(6,6))
        self.assertEqual(len(g["candidate_fields"]),3)
        self.assertTrue(all("Origem" not in f or "item_origem" in f for f in g["candidate_fields"]))
        state=pipeline.execute(self.pid,{**args,"candidate_id":g["candidate_id"],"report_id":state["grain"]["grain_discovery_report_id"],"description":"Observação mensal de um item da fonte","confirmed":True},"confirm-grain")
        state=pipeline.execute(self.pid,args,"dimensional")
        dim=state["dimensional"]
        self.assertEqual([m["name"] for m in dim["measure_candidates"]],["Valor"])
        self.assertEqual(dim["measure_candidates"][0]["additivity"],"REQUIRES_VALIDATION")
        tempo=next(d for d in dim["dimension_candidates"] if d["name"]=="tempo_mensal")
        self.assertEqual(tempo["cardinality"],3)
        self.assertEqual(len(tempo["business_identifier_fields"]),2)
        self.assertFalse(tempo["role_playing_roles"])
        self.assertTrue(any(d["human_readable_name"]=="Item de origem" for d in dim["dimension_candidates"]))
        self.assertTrue(all(d["effective_modeling_role"]=="IGNORED_FOR_ANALYTICS" for d in dim["field_decisions"] if d["source_field_id"].endswith(("linha_origem","coluna_origem"))))
        other=projects.create({"name":"Outro projeto","theme":"Teste"})["id"]
        with self.assertRaises(ValueError):structural.preview(other,{"analysis_id":a})


class CubeFromRegisteredSourceTests(unittest.TestCase):
    """Cubo a partir de fonte já cadastrada (XLSX) usando decisões do dicionário."""
    setUp=DomainIntegrationTests.setUp
    def _xlsx(self):
        import datetime, io, openpyxl
        wb=openpyxl.Workbook();ws=wb.active;ws.title="Resumo";ws.append(["x"])
        ws=wb.create_sheet("Empenhos")
        ws.append(["Relatório sintético"]);ws.append([])
        ws.append(["Número Empenho","Data Empenho","Unidade Gestora","Empenhado"])
        for i in range(30):
            ws.append([f"2025NE{i:04d}",datetime.date(2025,1+i%12,5),["Saúde","Educação","Obras"][i%3],1000.5+i])
        buf=io.BytesIO();wb.save(buf);return buf.getvalue()
    def test_from_source_uses_original_xlsx_and_dictionary(self):
        import bi_data_intake as intake, bi_domain_field_semantics as fs, bi_cube_api as api
        from core import cube
        from core.cube import builder
        with patch.dict("os.environ",{"BI_FACTORY_CUBE_ROOT":str(Path(self.tmp.name)/"cubes")}):
            raw=self._xlsx()
            a=intake.intake(self.pid,{"mode":"new","theme":"Prestação de contas","subject":"Empenho",
                "filename":"empenho.xlsx","base64":base64.b64encode(raw).decode()})
            aid=a["analysis_id"]
            ins=fs.inspect(self.pid,{"analysis_id":aid})
            f=next(x for x in ins["fields"] if x["name"]=="Unidade Gestora")
            self.assertIn("category",f["roles"])
            if True:
                fs.decide(self.pid,{"analysis_id":aid,"field_id":f["field_id"],"role":"category",
                    "meaning":"Unidade que executa a despesa","confirmed":True})
            man=api.de_fonte(self.pid,{"analysis_id":aid,"pack":"contabilidade_publica"})
            self.assertEqual(man["source"]["sheet"],"Empenhos")
            self.assertEqual(man["source"]["rows"],30)
            self.assertEqual(man["source"]["origin"][0]["analysis_id"],aid)
            self.assertEqual(man["source"]["sha256"],__import__("hashlib").sha256(raw).hexdigest())
            papel={m["coluna"]:m["papel"] for m in man["mapping"]}
            self.assertEqual(papel["Empenhado"],"medida")
            self.assertEqual(papel["Data Empenho"],"tempo")
            if True:
                ug=next(m for m in man["mapping"] if m["coluna"]=="Unidade Gestora")
                self.assertEqual(ug["papel"],"dimensao");self.assertIn("confirmado no dicionário",ug["motivo"])
            built=cube.construir(self.pid,man["id"])
            r=cube.consultar(self.pid,man["id"],[],[next(m["key"] for m in built["measures"] if m["key"]!="lancamentos")])
            self.assertAlmostEqual(sum(1000.5+i for i in range(30)),list(r["rows"][0].values())[-1] if isinstance(r["rows"][0],dict) else r["rows"][0][-1],places=2)
            b=intake.intake(self.pid,{"mode":"existing","domain_id":a["intake"]["domain"]["id"],
                "filename":"empenho-2.xlsx","base64":base64.b64encode(raw).decode()})["analysis_id"]
            dois=api.de_fonte(self.pid,{"analysis_ids":[aid,b]})
            self.assertEqual(dois["source"]["rows"],60);self.assertEqual(len(dois["source"]["origin"]),2)
            csvb=intake.intake(self.pid,{"mode":"existing","domain_id":a["intake"]["domain"]["id"],
                "filename":"outra.csv","base64":base64.b64encode(b"A,B\n1,2\n").decode()})["analysis_id"]
            with self.assertRaisesRegex(ValueError,"colunas diferentes"):api.de_fonte(self.pid,{"analysis_ids":[aid,csvb]})
            other=projects.create({"name":"Outro","theme":"T"})["id"]
            with self.assertRaises(ValueError):api.de_fonte(other,{"analysis_id":aid})
            with self.assertRaises(ValueError):api.de_fonte(self.pid,{"analysis_id":"../x"})
