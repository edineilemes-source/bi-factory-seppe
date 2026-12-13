"""Regression of local repository, literal text extraction and reviewed visual proposals."""
import base64
import io
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import bi_factory_projects as projects
import bi_knowledge_library as library
import bi_knowledge_memory as memory
import bi_knowledge_visual as visual
import bi_knowledge_readers as readers
from PIL import Image,ImageDraw,ImageFont

class TestLocalKnowledge(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.orig=projects.DIR,projects.REGISTRY
        projects.DIR=Path(self.tmp.name)
        projects.REGISTRY=projects.DIR/"projects.json"
        self.pid=projects.create({"name":"Local","theme":"RREO"})["id"]
        self.other=projects.create({"name":"Outro","theme":"Outro"})["id"]
    def tearDown(self):
        projects.DIR,projects.REGISTRY=self.orig
        self.tmp.cleanup()
    def upload(self,name,raw):
        return projects.upload({"project_id":self.pid,"filename":name,"base64":base64.b64encode(raw).decode(),"document_kind":"manual"})
    def png(self):
        img=Image.new("RGB",(1200,300),"white")
        draw=ImageDraw.Draw(img)
        font=ImageFont.truetype("DejaVuSans.ttf",64)
        draw.text((60,60),"RREO Relatorio Fiscal",font=font,fill="black")
        b=io.BytesIO();img.save(b,format="PNG");return b.getvalue()
    def test_formats_and_memory_scope(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr("word/document.xml",'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>RREO execução orçamentária</w:t></w:r></w:p></w:body></w:document>')
        fixtures=[("manual.txt",b"RREO e RGF"),("regra.docx",b.getvalue()),("regra.csv",b"campo,regra\nRREO,RGF"),("regra.json",b'{"relatorio":"RREO"}'),("regra.xml",b"<regra>RREO</regra>")]
        ids=[]
        for name,raw in fixtures:
            doc=self.upload(name,raw);ids.append(doc["id"])
            self.assertEqual(library.read_document_bytes(self.pid,doc["id"])[0],raw)
            self.assertEqual(library.read_selected({"project_id":self.pid,"document_ids":[doc["id"]]})["read"][0]["status"],"Indexado")
        self.assertEqual(memory.memory_status(self.pid)["indexed_documents"],len(fixtures))
        self.assertTrue(library.query_concepts(self.pid,"RREO")["matches"])
        self.assertFalse(library.query_concepts(self.other,"RREO")["matches"])
        library.delete_document(self.pid,ids[0])
        self.assertEqual(memory.memory_status(self.pid)["indexed_documents"],len(fixtures)-1)
        library.restore_document(self.pid,ids[0])
        self.assertEqual(memory.memory_status(self.pid)["indexed_documents"],len(fixtures))
        with self.assertRaises(ValueError):self.upload("bad.xml",b'<!DOCTYPE a [<!ENTITY bad SYSTEM "file:///etc/passwd">]><a>&bad;</a>')
    def test_visual_review_and_original_revocation(self):
        doc=self.upload("modelo.png",self.png())
        graph={"kind":"der","nodes":[{"id":"a","label":"Cliente","type":"entidade","details":""},{"id":"b","label":"Pedido","type":"entidade","details":""}],"edges":[{"from":"a","to":"b","label":"possui","cardinality":"unknown"}],"uncertainties":["cardinalidade não legível"]}
        row=visual.analyze(self.pid,{"document_id":doc["id"]},lambda raw,ext:(graph,{"name":"fixture","digest":"synthetic"}))
        self.assertEqual(row["status"],"candidate")
        self.assertFalse(visual.approved_for(self.pid,{doc["id"]}))
        with self.assertRaises(ValueError):visual.review(self.other,{"id":row["id"],"decision":"approved","confirmed":True})
        visual.review(self.pid,{"id":row["id"],"decision":"approved","confirmed":True})
        self.assertEqual(len(visual.approved_for(self.pid,{doc["id"]})),1)
        self.assertFalse(visual.approved_for(self.pid,set()))
        library.delete_document(self.pid,doc["id"])
        self.assertFalse(visual.approved_for(self.pid,{doc["id"]}))
        with self.assertRaises(ValueError):visual.validate({**graph,"edges":[{"from":"a","to":"missing","label":"","cardinality":""}]})
    @unittest.skipUnless(shutil.which("tesseract"),"OCR local não instalado")
    def test_real_ocr(self):
        doc=self.upload("relatorio.png",self.png())
        row=library.read_selected({"project_id":self.pid,"document_ids":[doc["id"]]})["read"][0]
        self.assertGreater(row["stats"]["pages_with_text"],0)
        self.assertTrue(library.query_concepts(self.pid,"RREO")["matches"])

    def test_legacy_id_and_duplicate_trash_are_removable(self):
        from uuid import UUID
        doc=self.upload("antigo.txt",b"RREO antigo")
        path=projects._sources_path(self.pid)
        rows=projects._read(path,[])
        legacy=UUID(doc["id"]).hex
        rows[0]["id"]=legacy
        projects._write(path,rows)
        original,trash=library._files(self.pid,rows[0])
        trash.parent.mkdir(parents=True,exist_ok=True)
        trash.write_bytes(original.read_bytes())
        result=library.delete_document(self.pid,legacy)
        self.assertEqual(result["document_id"],legacy)
        self.assertEqual(library.list_library(self.pid)["total"],0)
        self.assertEqual(original.read_bytes(),trash.read_bytes())
        library.restore_document(self.pid,legacy)
        self.assertEqual(library.read_document_bytes(self.pid,legacy)[0],b"RREO antigo")
    def test_delete_metadata_failure_rolls_back_move(self):
        doc=self.upload("falha.txt",b"RGF rollback")
        original,trash=library._files(self.pid,doc)
        with patch.object(projects,"_write",side_effect=OSError("synthetic write failure")):
            with self.assertRaises(OSError):library.delete_document(self.pid,doc["id"])
        self.assertTrue(original.is_file())
        self.assertFalse(trash.exists())
        self.assertEqual(library.list_library(self.pid)["total"],1)

    def test_lexical_rescan_preserves_reviews_and_reexecutes(self):
        import bi_knowledge_fast_scan as fast
        import bi_knowledge_compiler as compiler
        doc=self.upload("fiscal.txt",b"Receita Corrente Liquida. A Receita Corrente L\xc3\xadquida do Munic\xc3\xadpio e CAPAG. A despesa empenhada foi registrada.")
        library.read_selected({"project_id":self.pid,"document_ids":[doc["id"]]})
        root,docs,index=compiler.project_sources(self.pid)
        queue=fast.jobs(docs,index)
        db=compiler.open_store(root/"test-lexical.sqlite3")
        try:
            active={doc["id"]:doc["sha256"]}
            fast.scan(db,queue,lambda:False,lambda *_:None)
            records=compiler.catalog(db,active)
            self.assertGreaterEqual(len(records),2)
            compiler.review(db,active,records[0]["id"],"approved")
            compiler.review(db,active,records[1]["id"],"rejected")
            before=compiler.catalog(db,active)
            with patch.object(fast,"extract",wraps=fast.extract) as extract:
                fast.scan(db,queue,lambda:False,lambda *_:None)
                self.assertEqual(extract.call_count,0)
                progress=[]
                self.assertEqual(fast.scan(db,queue,lambda:False,lambda n,z:progress.append((n,z)),reprocess=True),(len(queue),len(queue)))
                self.assertEqual(extract.call_count,len(queue))
                self.assertEqual(progress[0],(0,len(queue)))
                self.assertEqual(progress[-1],(len(queue),len(queue)))
            self.assertEqual(compiler.catalog(db,active),before)
            self.assertEqual(fast.counts(db,queue),(len(queue),len(queue)))
        finally:db.close()

    def test_lexical_pending_processes_new_pdf_without_reopening_old_chunks(self):
        import bi_knowledge_fast_scan as fast
        import bi_knowledge_compiler as compiler
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        old=self.upload("anterior.txt",b"Este documento anterior trata da CAPAG e da despesa empenhada.")
        library.read_selected({"project_id":self.pid,"document_ids":[old["id"]]})
        root,docs,index=compiler.project_sources(self.pid)
        db=compiler.open_store(root/"test-pending.sqlite3")
        try:
            initial=fast.jobs(docs,index)
            self.assertTrue(initial)
            fast.scan(db,initial,lambda:False,lambda *_:None)
            active={old["id"]:old["sha256"]}
            prior=compiler.catalog(db,active)
            compiler.review(db,active,prior[0]["id"],"approved")
            before=compiler.catalog(db,active)

            # A real, text-based PDF; exercise the reader without depending on OCR.
            n=NameObject
            pdf=PdfWriter()
            page=pdf.add_blank_page(width=612,height=792)
            page[n("/Resources")]=DictionaryObject({n("/Font"):DictionaryObject({n("/F1"):DictionaryObject({
                n("/Type"):n("/Font"),n("/Subtype"):n("/Type1"),n("/BaseFont"):n("/Helvetica"),
            })})})
            stream=DecodedStreamObject()
            stream.set_data(b"BT /F1 12 Tf 70 700 Td (A despesa liquidada consta nesta pagina do novo documento fiscal.) Tj ET")
            page.replace_contents(stream)
            raw=io.BytesIO()
            pdf.write(raw)
            new=self.upload("novo.pdf",raw.getvalue())
            response=library.read_selected({"project_id":self.pid,"document_ids":[new["id"]]})
            self.assertEqual(response["read"][0]["status"],"Indexado")
            _,docs,index=compiler.project_sources(self.pid)
            expanded=fast.jobs(docs,index)
            pending=[j for j in expanded if j[1]["id"]==new["id"]]
            self.assertTrue(pending)
            self.assertEqual(fast.counts(db,expanded),(len(initial),len(expanded)))
            with patch.object(fast,"extract",wraps=fast.extract) as extract:
                self.assertEqual(fast.scan(db,expanded,lambda:False,lambda *_:None),(len(expanded),len(expanded)))
                self.assertEqual(extract.call_count,len(pending))
                self.assertTrue(all("despesa liquidada" in call.args[0] for call in extract.call_args_list))
            self.assertEqual(compiler.catalog(db,active),before)
            new_records=compiler.catalog(db,{new["id"]:new["sha256"]})
            self.assertTrue(any(r["name"]=="despesa liquidada" and r["evidence"]["page"]==1 for r in new_records))
        finally:db.close()
