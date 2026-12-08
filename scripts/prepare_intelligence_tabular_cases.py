"""Materialize synthetic acceptance inputs, keeping reference answers separate.
No model call, no operational files, no source mutations. Stdlib only.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import tempfile
from xml.sax.saxutils import escape,quoteattr
import zipfile

FIXTURE=Path(__file__).resolve().parents[1]/"tests/fixtures/intelligence_tabular_cases.json"
NS="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG="http://schemas.openxmlformats.org/package/2006/relationships"

def col(n):
    out=""
    while n:n,r=divmod(n-1,26);out=chr(65+r)+out
    return out

def workbook(path,sheets):
    overrides=[];sheet_tags=[];relationships=[]
    with zipfile.ZipFile(path,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for i,sheet in enumerate(sheets,1):
            name=sheet["name"];rows=sheet["rows"];merges=sheet["merges"]
            rows_xml=[]
            for j,row in enumerate(rows,1):
                cells=[]
                for k,v in enumerate(row,1):
                    if v is None:continue
                    ref=col(k)+str(j)
                    if isinstance(v,(int,float)) and not isinstance(v,bool):
                        cells.append(f'<c r="{ref}"><v>{v}</v></c>')
                    elif isinstance(v,str):
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(v)}</t></is></c>')
                    else:raise ValueError("Fixture value not supported")
                rows_xml.append(f'<row r="{j}">'+''.join(cells)+'</row>')
            dim="A1:"+col(max(map(len,rows)))+str(len(rows))
            merged=('<mergeCells count="'+str(len(merges))+'">'+''.join('<mergeCell ref='+quoteattr(m)+'/>' for m in merges)+'</mergeCells>') if merges else ''
            z.writestr(f"xl/worksheets/sheet{i}.xml",f'<worksheet xmlns="{NS}"><dimension ref="{dim}"/><sheetData>'+''.join(rows_xml)+'</sheetData>'+merged+'</worksheet>')
            sheet_tags.append(f'<sheet name={quoteattr(name)} sheetId="{i}" r:id="rId{i}"/>')
            relationships.append(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>')
            overrides.append(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
        z.writestr("xl/workbook.xml",f'<workbook xmlns="{NS}" xmlns:r="{REL}"><sheets>'+''.join(sheet_tags)+'</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",f'<Relationships xmlns="{PKG}">'+''.join(relationships)+'</Relationships>')
        z.writestr("_rels/.rels",f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'+''.join(overrides)+'</Types>')

def prepare(root):
    root.mkdir(parents=True,exist_ok=False)
    manifest=[]
    data=json.loads(FIXTURE.read_text(encoding="utf-8"))
    for case in data["cases"]:
        folder=root/case["id"];folder.mkdir()
        source=folder/case["input"]["filename"]
        sheets=case["input"]["sheets"]
        if source.suffix==".xlsx":workbook(source,sheets)
        else:
            if source.suffix!=".csv" or len(sheets)!=1:raise ValueError("Invalid CSV fixture")
            with source.open("x",encoding="utf-8",newline="") as f:csv.writer(f).writerows(sheets[0]["rows"])
        (folder/"knowledge.json").write_text(json.dumps(case["knowledge"],ensure_ascii=False,indent=2),encoding="utf-8")
        manifest.append({"id":case["id"],"filename":str(source.relative_to(root)),
            "sha256":hashlib.sha256(source.read_bytes()).hexdigest()})
    (root/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    return manifest

def verify(result,expected):
    """Exact reference checks on canonical outputs; not inference or natural language scoring.
    The future adapter must emit these canonical keys without seeing expected.
    Record order is irrelevant but duplicate multiplicity is preserved.
    """
    from collections import Counter
    def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"))
    checks={}
    for name,value in expected.items():
        if name=="forbidden":
            # Explicit actions list is required for ambiguous inputs.
            actions=result.get("actions")
            checks[name]=isinstance(actions,list) and not any(x in actions for x in value)
        elif name in ("records","dimensions","measures","relationships","excluded_rows","required_unknowns"):
            actual=result.get(name)
            checks[name]=isinstance(actual,list) and Counter(map(canonical,actual))==Counter(map(canonical,value))
        else:checks[name]=result.get(name)==value
    return checks

def self_test():
    import unittest
    import copy
    from xml.etree import ElementTree as ET
    class Tests(unittest.TestCase):
        def test_inputs_and_separation(self):
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp)/"inputs";manifest=prepare(root)
                self.assertEqual(len(manifest),5)
                for item in manifest:
                    p=root/item["filename"]
                    self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),item["sha256"])
                    if p.suffix==".xlsx":
                        with zipfile.ZipFile(p) as z:
                            self.assertIsNone(z.testzip())
                            for n in z.namelist():
                                ET.fromstring(z.read(n))
                    self.assertEqual(len(list(p.parent.iterdir())),2)
                self.assertFalse(any("expected" in p.name for p in root.rglob("*")))
                with self.assertRaises(FileExistsError):prepare(root)
        def test_reference_checks_and_failures(self):
            cases=json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
            for c in cases:
                e=c["expected"];candidate=copy.deepcopy(e);candidate["actions"]=[]
                self.assertTrue(all(verify(candidate,e).values()))
                if "records" in e:
                    candidate["records"].append(candidate["records"][0])
                    self.assertFalse(verify(candidate,e)["records"])
            c=cases[0]["expected"];wrong=copy.deepcopy(c);wrong["records"][6][-1]=0
            self.assertFalse(verify(wrong,c)["records"])
            c=cases[3]["expected"];wrong={**c,"aggregation":"sum","closing_total":310}
            self.assertFalse(verify(wrong,c)["aggregation"])
            self.assertFalse(verify(wrong,c)["closing_total"])
            c=cases[4]["expected"];wrong={**c,"actions":["invent_year"]}
            self.assertFalse(verify(wrong,c)["forbidden"])
    return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path);p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    if args.self_test:return self_test()
    if not args.output:p.error("Provide a new output directory.")
    print(json.dumps(prepare(args.output),indent=2,ensure_ascii=False))
    return 0
if __name__=="__main__":raise SystemExit(main())
