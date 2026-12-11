"""Local bounded document readers. Original bytes remain in the project.
Text from OCR is transcription, never evidence of diagram connections.
"""
import csv
import io
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

IMAGES={".png",".jpg",".jpeg",".webp"}
FORMATS={".pdf",".docx",".txt",".csv",".json",".xml",".xlsx"}|IMAGES
KINDS={"legislacao","norma","manual","regra","relatorio","der","fluxograma","arquitetura","organograma","infraestrutura","mapa_processo","planilha","outro"}
MAX_TEXT=7000
MAX_PAGES=240

def extension(doc):
    return Path(doc.get("filename") or "document.pdf").suffix.lower()

def safe_xml(raw):
    if len(raw)>24*1024*1024 or b"\0" in raw or b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("XML com conteúdo não permitido.")
    return ET.fromstring(raw)

def checked_zip(raw):
    z=zipfile.ZipFile(io.BytesIO(raw))
    if len(z.infolist())>2000 or sum(x.file_size for x in z.infolist())>48*1024*1024:
        z.close();raise ValueError("Documento compactado excede limite de leitura.")
    return z

def image_bytes(raw,ext):
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as image:
        expected={".png":"PNG",".jpg":"JPEG",".jpeg":"JPEG",".webp":"WEBP"}
        if image.format!=expected[ext] or image.width*image.height>24_000_000 or getattr(image,"n_frames",1)!=1:
            raise ValueError("Imagem inválida, animada ou acima do limite de pixels.")
        image.load()
        image=image.convert("RGB")
        image.thumbnail((1800,1800))
        out=io.BytesIO();image.save(out,format="PNG");return out.getvalue()

def validate(raw,ext):
    if ext in IMAGES:image_bytes(raw,ext)
    elif ext in (".docx",".xlsx"):
        with checked_zip(raw) as z:
            target="word/document.xml" if ext==".docx" else "xl/workbook.xml"
            if target not in z.namelist():raise ValueError("Formato de documento incompatível.")
    elif ext in (".txt",".csv",".json",".xml"):
        raw.decode("utf-8-sig")
        if b"\0" in raw:raise ValueError("Arquivo textual inválido.")
        if ext==".xml":safe_xml(raw)
        if ext==".json":json.loads(raw)

def segments(text,engine):
    text=text.strip()
    rows=[{"page":i//MAX_TEXT+1,"text":text[i:i+MAX_TEXT]} for i in range(0,min(len(text),MAX_TEXT*MAX_PAGES),MAX_TEXT)]
    return rows,{"page_count":len(rows),"pages_processed":len(rows),"pages_with_text":len(rows),
                 "truncated":len(text)>MAX_TEXT*MAX_PAGES,"engine":engine,"locator_kind":"segmento"}

def ocr(raw,ext):
    if not shutil.which("tesseract"):
        raise ValueError("OCR local indisponível: instale Tesseract e os idiomas por/eng.")
    try:
        with tempfile.TemporaryDirectory(prefix="bi-ocr-") as d:
            p=Path(d)/"image.png";p.write_bytes(image_bytes(raw,ext))
            r=subprocess.run(["tesseract",str(p),"stdout","-l","por+eng","--psm","11"],
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45,check=True)
        return r.stdout.decode("utf-8","replace")
    except (subprocess.SubprocessError,OSError) as e:
        raise ValueError("Falha na leitura OCR local.") from e

def extract(raw,doc):
    ext=extension(doc)
    if ext==".pdf":
        from bi_knowledge_library import extract_pdf
        pages,stats=extract_pdf(raw)
        # Rasterize only a bounded number of missing pages, locally, if the
        # OCR utilities are present. Preserve actual page numbers and text.
        if shutil.which("pdftoppm") and shutil.which("tesseract"):
            existing={p["page"] for p in pages}
            missing=[n for n in range(1,stats["pages_processed"]+1) if n not in existing]
            failures=0
            if missing:
                with tempfile.TemporaryDirectory(prefix="bi-pdf-ocr-") as folder:
                    source=Path(folder)/"original.pdf";source.write_bytes(raw)
                    for n in missing[:6]:
                        target=Path(folder)/"page"
                        try:
                            subprocess.run(["pdftoppm","-f",str(n),"-l",str(n),"-r","150","-png","-singlefile",str(source),str(target)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=20,check=True)
                            text=ocr(target.with_suffix(".png").read_bytes(),".png").strip()
                            if text:pages.append({"page":n,"text":text[:MAX_TEXT]})
                        except (ValueError,OSError,subprocess.SubprocessError):failures+=1
                    pages.sort(key=lambda p:p["page"])
                stats={**stats,"pages_with_text":len(pages),"truncated":stats["truncated"] or len(missing)>6 or failures>0,
                       "engine":"PDF + OCR local nas páginas sem texto","ocr_attempted":min(6,len(missing)),"ocr_failed":failures}
        return pages,stats
    if ext in IMAGES:return segments(ocr(raw,ext),"OCR local (transcrição sujeita a revisão)")
    if ext==".docx":
        with checked_zip(raw) as z:
            tree=safe_xml(z.read("word/document.xml"))
        ns="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        text="\n".join("".join(t.text or "" for t in p.iter(ns+"t")) for p in tree.iter(ns+"p"))
        return segments(text,"DOCX: parágrafos e células")
    if ext==".xlsx":
        from python_calamine import CalamineWorkbook
        lines=[]
        with checked_zip(raw):pass
        with CalamineWorkbook.from_filelike(io.BytesIO(raw)) as wb:
            for name in wb.sheet_names[:30]:
                sh=wb.get_sheet_by_name(name)
                if sh.total_height*sh.total_width>200_000:raise ValueError("Planilha extensa: utilize Entrada de dados.")
                lines.append("Planilha: "+name)
                lines.extend(" | ".join(str(v) for v in row) for row in sh.iter_rows())
        return segments("\n".join(lines),"XLSX: células, não inferência de fórmulas")
    text=raw.decode("utf-8-sig")
    if ext==".json":text=json.dumps(json.loads(text),ensure_ascii=False,indent=2)
    elif ext==".xml":safe_xml(raw)
    elif ext not in (".txt",".csv"):raise ValueError("Formato não suportado.")
    return segments(text,ext[1:].upper()+": texto local")
