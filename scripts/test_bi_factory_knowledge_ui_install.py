"""Valida instalação pontual da UI Conhecimento sem sobrescrever checkout customizado."""
from pathlib import Path
import importlib.util
import tempfile
import unittest
from unittest.mock import patch

SOURCE=Path(__file__).with_name("bi_factory_knowledge_ui_install.py")
SPEC=importlib.util.spec_from_file_location("bi_factory_knowledge_ui_install",SOURCE)
installer=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)

def legacy_main():
    modern=(Path(__file__).parents[1]/"web/bi_factory/src/main.jsx").read_text()
    return modern.replace('import KnowledgeWorkspace from "./KnowledgeWorkspace";',
                          'import OfficialKnowledgeSearch from "./OfficialKnowledgeSearch";'
    ).replace("<KnowledgeWorkspace ","<OfficialKnowledgeSearch ")

class KnowledgeScreenInstallTests(unittest.TestCase):
    def test_updates_only_two_spans_on_main(self):
        old=legacy_main()
        changed=installer.main_patch(old)
        self.assertEqual(changed,
            old.replace('import OfficialKnowledgeSearch from "./OfficialKnowledgeSearch";',
                        'import KnowledgeWorkspace from "./KnowledgeWorkspace";'
            ).replace("<OfficialKnowledgeSearch ","<KnowledgeWorkspace "))
        self.assertEqual(installer.main_patch(changed),changed)
        self.assertIn("FiscalSourcePicker",changed)
        self.assertIn("visual-8507",changed)

    def test_accepts_legacy_knowledgestart_entry(self):
        old=('import KnowledgeStart from "./KnowledgeStart.jsx";\n'
             'const App=()=>section==="Conhecimento"?'
             '<KnowledgeStart key={activeProject.id} project={activeProject}/>:null;\n')
        patched=installer.main_patch(old)
        self.assertIn('import KnowledgeWorkspace from "./KnowledgeWorkspace";',patched)
        self.assertIn('<KnowledgeWorkspace key={activeProject.id}',patched)

    def test_rejects_unknown_or_duplicate_routes(self):
        for source in (
            'import React from "react";\nconst A=()=> <main/>',
            'import OfficialKnowledgeSearch from "./OfficialKnowledgeSearch";\n'
            'const A=()=>section==="Conhecimento"?'
            '<OfficialKnowledgeSearch/><OfficialKnowledgeSearch/>:null;',
            'import OfficialKnowledgeSearch from "./OfficialKnowledgeSearch";\n'
            'import KnowledgeStart from "./KnowledgeStart";\n'
            'const A=()=>section==="Conhecimento"?<OfficialKnowledgeSearch/>:null;'
        ):
            with self.assertRaisesRegex(RuntimeError,"_NAO_UNICO"):
                installer.main_patch(source)

    def test_component_allowlist_does_not_include_storage_or_old_pages(self):
        self.assertEqual(len(installer.NEW),5)
        for path in installer.TARGETS:
            self.assertTrue(path.startswith("web/bi_factory/src/"))
            self.assertNotIn("storage",path)
            self.assertNotIn("OfficialKnowledgeSearch",path)
            self.assertNotIn("KnowledgeLibrary.jsx",path)
        self.assertEqual(installer.TARGETS[-1],"web/bi_factory/src/main.jsx")

    def test_local_file_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            out=root/"data.txt";out.write_text("private")
            link=root/"web/bi_factory/src/main.jsx"
            link.parent.mkdir(parents=True)
            link.symlink_to(out)
            with patch.object(installer,"ROOT",root):
                with self.assertRaisesRegex(RuntimeError,"CAMINHO_FORA_DO_CHECKOUT"):
                    installer.local_bytes(link)

    def test_fetch_rejects_non_allowlist_name(self):
        with self.assertRaisesRegex(RuntimeError,"CAMINHO_NAO_AUTORIZADO"):
            installer.git_bytes("a"*40,"storage/information_products/registry.json")

    def test_unauthorized_branch_blocks_before_reading_data(self):
        with patch.object(installer,"ROOT",Path("/tmp/unknown-checkout")):
            with self.assertRaisesRegex(RuntimeError,"CHECKOUT_NAO_LOCALIZADO"):
                installer.authorized_ref()

    def test_chat_uses_project_scoped_ask_endpoint_and_displays_sources(self):
        root=Path(__file__).parents[1]/"web/bi_factory/src"
        chat=(root/"KnowledgeChat.jsx").read_text()
        workspace=(root/"KnowledgeWorkspace.jsx").read_text()
        source=(root/"KnowledgeSourceSearch.jsx").read_text()
        overview=(root/"KnowledgeLibraryOverview.jsx").read_text()
        self.assertIn('base+"/ask-knowledge-jobs"',chat)
        self.assertIn('base+"/knowledge-memory"',chat)
        self.assertIn('ticket.job_id',chat)
        self.assertIn('HTTP "+resp.status',chat)
        self.assertIn('item.page',chat)
        self.assertIn('answer_type==="excerpt"',chat)
        self.assertIn('useState("perguntar")',workspace)
        self.assertIn('KnowledgeSourceSearch',workspace)
        self.assertIn('KnowledgeLibraryOverview',workspace)
        self.assertIn('base+"/discover"',source)
        self.assertIn('base+"/approve"',source)
        self.assertIn('base+"/documents"',source)
        self.assertIn('<KnowledgeLibrary',overview)

if __name__=="__main__":
    unittest.main(verbosity=2)
