"""Testes offline de proteção ao checkout e do keep_alive da IA local."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).parent
SPEC=importlib.util.spec_from_file_location("followup",ROOT/"bi_factory_knowledge_followup_install.py")
mod=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class FollowupTests(unittest.TestCase):
    def test_keep_warm_preserves_compact_context(self):
        raw=(ROOT/"bi_knowledge_library.py").read_text().replace('"keep_alive":"10m",','',1)
        a,z=mod.func_range(raw,"interpret_for_model")
        body=raw[a:z]
        self.assertIn('    snippets=[]',body)
        custom=raw[:a]+body.replace('    snippets=[]',
                         '    # BI_FACTORY_RAG_FULL_QUESTION_V1\n    snippets=[]',1)+raw[z:]
        patched=mod.keep_warm(custom)
        self.assertIn(mod.KEEP_WARM_MARKER,patched)
        self.assertIn('"keep_alive":"10m"',patched)
        self.assertEqual(patched.count('"keep_alive":"10m"'),1)
        self.assertEqual(mod.keep_warm(patched),patched)
        self.assertEqual(raw[:a],patched[:a])
        self.assertIn('query_concepts',patched)
        compile(patched,"bi_knowledge_library.py","exec")
        # Não altera configurações da inferência já homologadas.
        self.assertIn('"num_predict":350,"num_ctx":4096',patched)

    def test_does_not_patch_unknown_profile(self):
        source=(ROOT/"bi_knowledge_library.py").read_text()
        with self.assertRaisesRegex(RuntimeError,"PERFIL_COMPACTO_2_NAO_IDENTIFICADO"):
            mod.keep_warm(source)

    def test_three_way_merge_preserves_unrelated_local_changes(self):
        base=b"A\nB\nC\nD\nE\nF\nG\nH\nI\nJ\nK\n"
        current=b"A\nB\nC\nD\nE\nF\nG\nH\nI LOCAL\nJ\nK\n"
        new=b"A\nB NEW\nC\nD\nE\nF\nG\nH\nI\nJ\nK\n"
        merged=mod.merge_ui("KnowledgeChat.jsx",current,base,new)
        self.assertIn(b"B NEW",merged)
        self.assertIn(b"I LOCAL",merged)

    def test_three_way_merge_blocks_overlapping_changes(self):
        base=b"A\nB\nC\nD\nE\n"
        current=b"A\nLOCAL CHANGE\nC\nD\nE\n"
        new=b"A\nREMOTE CHANGE\nC\nD\nE\n"
        with self.assertRaisesRegex(RuntimeError,"CONFLITO_UI_LOCAL"):
            mod.merge_ui("KnowledgeChat.jsx",current,base,new)

if __name__=="__main__":
    unittest.main(verbosity=2)
