"""Vue should not claim ordinary JS/TS files during detection or routing."""
from pathlib import Path
import tempfile
import unittest

from serena.util.inspection import determine_programming_language_composition
from solidlsp.ls_config import Language


class VueDetection(unittest.TestCase):
    def test_file_families(self):
        for lang in Language.iter_all():
            self.assertIsNotNone(lang.get_source_fn_matcher())
        self.assertTrue(Language.PYTHON.get_source_fn_matcher().is_relevant_filename("app.py"))
        self.assertTrue(Language.VUE.get_source_fn_matcher().is_relevant_filename("App.vue"))
        for name in ("app.js", "app.ts", "app.jsx", "app.tsx", "app.mjs", "app.cjs", "app.mts", "app.cts"):
            self.assertFalse(Language.VUE.get_source_fn_matcher().is_relevant_filename(name))
            self.assertTrue(Language.TYPESCRIPT.get_source_fn_matcher().is_relevant_filename(name))

    def test_actual_vue_and_flow_detection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/"app.js").write_text("function app() {}")
            counts = determine_programming_language_composition(directory)
            self.assertIn(Language.TYPESCRIPT, counts)
            self.assertNotIn(Language.VUE, counts)
            (root/"App.vue").write_text("<template>Hello</template>")
            self.assertIn(Language.VUE, determine_programming_language_composition(directory))
            (root/".flowconfig").write_text("[ignore]\n")
            counts = determine_programming_language_composition(directory)
            self.assertIn(Language.JAVASCRIPT_FLOW, counts)
            self.assertIn(Language.VUE, counts)
            self.assertNotIn(Language.TYPESCRIPT, counts)


if __name__ == "__main__":
    unittest.main()
