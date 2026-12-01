"""Integração segura em checkout: testes de transformações e backup/rollback."""
import ast
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).parent))
SPEC=importlib.util.spec_from_file_location(
    "bi_factory_integrate_unified",
    Path(__file__).with_name("bi_factory_integrate_unified.py"))
unify=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(unify)


class IntegrationTests(unittest.TestCase):
    def test_api_route_is_injected_before_original_handler(self):
        code="""class Handler:
    def do_GET(self) -> None:
        return 1
"""
        updated=unify.change_api(code)
        ast.parse(updated)
        self.assertIn('"/api/fiscal-catalog"',updated)
        self.assertIn('return 1',updated)
        self.assertEqual(unify.change_api(updated),updated)

    def test_api_unknown_handler_does_not_modify(self):
        with self.assertRaisesRegex(RuntimeError,"API_DO_GET_NAO_RECONHECIDO"):
            unify.change_api("def do_something_else(): pass\n")

    def test_memory_extends_without_deleting_user_functions(self):
        code="""def memory_status(project_id):
    return {"local": True}
def index_project(payload):
    return {"local": payload}
"""
        updated=unify.change_memory(code)
        ast.parse(updated)
        self.assertIn('return {"local": True}',updated)
        self.assertIn('return _bi_previous_index_project(payload)',updated)
        self.assertIn('approve_concept',updated)
        self.assertEqual(unify.change_memory(updated),updated)

    def test_main_adds_picker_only_to_product_form(self):
        code=('import React from "react";\n'
              'function App(){const [draft,setDraft]=useState({});return <section>{creation==="product"&&'
              '<><label>Responsável técnico<input value={draft.technical_owner}/></label></>}</section>}\n')
        patched=unify.change_main(code)
        self.assertIn('import FiscalSourcePicker',patched)
        self.assertIn('bimester={draft.fiscal_bimestre}',patched)
        self.assertEqual(patched.count('<FiscalSourcePicker'),1)
        self.assertEqual(unify.change_main(patched),patched)
        self.assertIn('<label>Responsável técnico',patched)

    def test_main_with_local_product_name_field_and_no_technical_owner(self):
        source=('import React from "react";\n'
                'function App(){const [draft,setDraft]=useState({});return <div>'
                '{creation==="product"&&<section className="form"><label>Nome do produto'
                '<input value={draft.name}/></label></section>}</div>}\n')
        patched=unify.change_main(source)
        self.assertIn('<FiscalSourcePicker year={draft.fiscal_ano}',patched)
        self.assertIn('<label>Nome do produto',patched)
        self.assertEqual(unify.change_main(patched),patched)

    def test_main_shared_catalog_form_keeps_other_sections_and_many_labels(self):
        source=('import React from "react";\n'
                'function App(){const [draft,setDraft]=useState({}); return <main>'
                '<label>Nome <input value={another.name}/></label>'
                '{creation&&<div className="catalogForm">'
                '<h3>{creation==="product"?"Novo produto":"Novo componente"}</h3>'
                '<label>Nome <input value={draft.name}/></label>'
                '{creation==="product"?<label>Nome do produto<input value={draft.name}/></label>:null}'
                '</div>}<label>Nome <input value={item.name}/></label></main>}\n')
        changed=unify.change_main(source)
        self.assertIn('{creation==="product"&&<FiscalSourcePicker',changed)
        self.assertEqual(changed.count("<FiscalSourcePicker"),1)
        self.assertIn("<label>Nome <input value={another.name}/></label>",changed)
        self.assertEqual(unify.change_main(changed),changed)

    def test_main_fragment_product_form_with_multiple_names(self):
        source=('import React from "react";\n'
                'function App(){const [draft,setDraft]=useState({});return <div>'
                '<label>Nome <input value={other.name}/></label>'
                '{creation==="product"&&<><label>Tipo<input value={draft.type}/></label>'
                '<label>Nome<input value={draft.name}/></label></>}'
                '<label>Nome<input value={last.name}/></label></div>}\n')
        changed=unify.change_main(source)
        self.assertIn('creation==="product"&&<><FiscalSourcePicker',changed)
        self.assertEqual(changed.count("<FiscalSourcePicker"),1)

    def test_main_two_product_sections_blocks_instead_of_guessing(self):
        source=('import React from "react";\n'
                'function App(){const [draft,setDraft]=useState({});return <div>'
                '{creation==="product"&&<><input value={draft.type}/></>}'
                '{creation==="product"&&<><input value={draft.folder_id}/></>}'
                '</div>}\n')
        with self.assertRaisesRegex(RuntimeError,"FORMULARIO_PRODUTO_NAO_RECONHECIDO"):
            unify.change_main(source)

    def test_main_full_remote_form_without_new_widget(self):
        main=Path(__file__).parents[1]/"web/bi_factory/src/main.jsx"
        source=main.read_text(encoding="utf-8")
        source=source.replace('import FiscalSourcePicker from "./FiscalSourcePicker";', "")
        source=source.replace('<FiscalSourcePicker year={draft.fiscal_ano} bimester={draft.fiscal_bimestre} onChange={patch=>setDraft(old=>({...old,...patch}))}/>',"")
        self.assertNotIn("FiscalSourcePicker",source)
        changed=unify.change_main(source)
        self.assertIn("import FiscalSourcePicker",changed)
        self.assertEqual(changed.count("<FiscalSourcePicker"),1)

    def test_main_unknown_form_reports_only_safe_structural_counts(self):
        source=('import React from "react";\n'
                'function App(){const [draft,setDraft]=useState({});'
                'return <div>{creation==="product"&&<span>ALGO_SIGILOSO_XYZ'
                '</span>}</div>}')
        with self.assertRaisesRegex(RuntimeError,"FORMULARIO_PRODUTO_NAO_RECONHECIDO") as exc:
            unify.change_main(source)
        self.assertNotIn("ALGO_SIGILOSO_XYZ",str(exc.exception))
        self.assertIn("creation_product:1",str(exc.exception))

    def test_main_unknown_product_form_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError,"FORMULARIO_PRODUTO_NAO_RECONHECIDO"):
            unify.change_main('import React from "react";\nfunction App(){return <section />}\n')

    def test_styles_preserve_existing(self):
        source=".userStyle{color:red}\n"
        amended=unify.change_style(source)
        self.assertIn(source.strip(),amended)
        self.assertIn(".fiscalSourcePicker",amended)
        self.assertEqual(unify.change_style(amended),amended)

    def make_tree(self,root):
        for name in unify.TARGETS:
            f=root/name
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes(("original "+name).encode())
        # Arquivo fora da allowlist de alterações deve ficar intacto.
        extra=root/"storage/information_products/registry.json"
        extra.parent.mkdir(parents=True,exist_ok=True)
        extra.write_text('{"products":["never-write"]}')
        return extra

    def test_atomic_integration_backups_and_only_allowed_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/".git").mkdir()
            source=root/"source";dest=root/"staged"
            source.mkdir();dest.mkdir()
            extra=self.make_tree(source)
            for name in unify.TARGETS:
                p=dest/name;p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(("integrated "+name).encode())
            baseline={n:(source/n).read_bytes() for n in unify.TARGETS}
            with patch.object(unify,"ROOT",source),patch.object(unify,"BRIDGE",source/".git/bi-factory-bridge-v2"),\
                 patch.object(unify,"api_process",return_value=(123,["python3"],{})),\
                 patch.object(unify,"http_health",return_value=True),\
                 patch.object(unify,"_restart_api") as restart:
                result=unify.install_candidate(dest,987,{},"a"*40,root/"local.log")
            self.assertIn("INTEGRACAO_APLICADA",result)
            for name in unify.TARGETS:
                self.assertEqual((source/name).read_bytes(),(dest/name).read_bytes())
                self.assertEqual((source/".git/bi-factory-bridge-v2/backups/issue-987/original"/name).read_bytes(),baseline[name])
            restart.assert_called_once()
            self.assertEqual(extra.read_text(),'{"products":["never-write"]}')

    def test_failure_restores_all_originals(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/"source";dest=root/"staged"
            source.mkdir();dest.mkdir()
            (source/".git").mkdir()
            extra=self.make_tree(source)
            for name in unify.TARGETS:
                p=dest/name;p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(("modded "+name).encode())
            before={n:(source/n).read_bytes() for n in unify.TARGETS}
            # Primeiro health=sim; segundo (depois do restart)=não;
            # após rollback health=sim. Falha NÃO deve deixar arquivos alterados.
            with patch.object(unify,"ROOT",source),patch.object(unify,"BRIDGE",source/".git/bi-factory-bridge-v2"),\
                 patch.object(unify,"api_process",return_value=(123,["python3"],{})),\
                 patch.object(unify,"http_health",side_effect=[True,False,True]),\
                 patch.object(unify,"_restart_api") as restart:
                with self.assertRaisesRegex(RuntimeError,"ENDPOINTS_INTEGRACAO_FALHARAM"):
                    unify.install_candidate(dest,988,{},"b"*40,root/"local.log")
            for name in unify.TARGETS:
                self.assertEqual((source/name).read_bytes(),before[name])
            self.assertIn("never-write",extra.read_text())
            self.assertEqual(restart.call_count,2)

    def test_preflight_failed_never_modifies_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/"source";dest=root/"staged"
            source.mkdir();dest.mkdir()
            self.make_tree(source)
            for name in unify.TARGETS:
                p=dest/name;p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text("different")
            original=(source/unify.TARGETS[0]).read_bytes()
            with patch.object(unify,"ROOT",source),patch.object(unify,"api_process",
                  side_effect=RuntimeError("API_8505_PROCESSO_NAO_IDENTIFICADO_UNICAMENTE")):
                with self.assertRaisesRegex(RuntimeError,"API_8505_PROCESSO"):
                    unify.install_candidate(dest,989,{},"a"*40,root/"local.log")
            self.assertEqual((source/unify.TARGETS[0]).read_bytes(),original)

    def test_catalog_does_not_invent_missing_bimesters(self):
        path=Path(__file__).with_name("bi_factory_fiscal_catalog.py")
        s=importlib.util.spec_from_file_location("bi_factory_fiscal_catalog",path)
        mod=importlib.util.module_from_spec(s);s.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            self.assertEqual(mod.fiscal_catalog(root)["available"],[])
            p=root/"storage/reports/official_fiscal/rreo-2025-dashboard.csv"
            p.parent.mkdir(parents=True)
            p.write_text("ano,bimestre,valor\n2025,1,100\n2025,6,105\n2026,0,50\n")
            self.assertEqual(mod.fiscal_catalog(root)["available"],
                             [{"ano":2025,"bimestre":1},{"ano":2025,"bimestre":6}])
            self.assertEqual(mod.fiscal_catalog(root)["status"],"parcial")


if __name__=="__main__":
    unittest.main(verbosity=2)
