"""Flow remains the JS server while sparse TypeScript files stay supported."""
import tempfile
import unittest
from unittest.mock import patch
from serena.config.serena_config import ProjectConfig, SerenaConfig
from solidlsp.ls_config import Language


class FlowTypeScriptSelection(unittest.TestCase):
    def test_autogeneration(self):
        flow, ts, py = Language.JAVASCRIPT_FLOW, Language.TYPESCRIPT, Language.PYTHON
        for composition, expected in (
            ({flow: 99, ts: 1}, [flow, ts]),
            ({flow: 80, ts: 20}, [flow, ts]),
            ({flow: 100}, [flow]),
            ({py: 99, ts: 1}, [py]),
        ):
            with self.subTest(composition=composition), tempfile.TemporaryDirectory() as root:
                with patch('serena.config.serena_config.determine_programming_language_composition', return_value=composition):
                    config = ProjectConfig.autogenerate(root, SerenaConfig(gui_log_window=False, web_dashboard=False), save_to_disk=False)
                self.assertEqual(config.languages, expected)


if __name__ == '__main__':
    unittest.main()
