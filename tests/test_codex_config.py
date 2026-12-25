import importlib.util
from pathlib import Path
import unittest


spec = importlib.util.spec_from_file_location(
    "codex_config", Path(__file__).resolve().parents[1] / "scripts/codex_config.py")
codex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(codex)

SHARED = '# shared\nmodel = "new"\n\n[tui]\nstatus_line = ["model"]\nvim_mode_default = true\n'


class CodexConfigTests(unittest.TestCase):
    def check(self, original, expected, shared=SHARED):
        updated = codex.update_config(original, shared)
        self.assertEqual(updated, expected)
        self.assertEqual(codex.update_config(updated, shared), updated)

    def test_create_config(self):
        self.check("", 'model = "new"\n\n[tui]\nstatus_line = ["model"]\nvim_mode_default = true\n')

    def test_replace_values_preserving_local_settings(self):
        local = '[projects."/machine/path"]\ntrust_level = "trusted"\n[tui]\nvim_mode_default = true # keep\n'
        suffix = 'screen_reader_detection_done = true\n[tui.nux]\nvim_mode_default = false\n'
        self.check('model = "old"\n' + local + 'status_line = [\n  "a", # ]\n  "b",\n]\n' + suffix,
                   'model = "new"\n' + local + 'status_line = ["model"]\n' + suffix)

    def test_add_missing_keys_to_their_own_table(self):
        self.check('other = 1\n[tui] # preferences\nx = 1\n[tui.other]\nstatus_line = []',
                   'model = "new"\nother = 1\n[tui] # preferences\nstatus_line = ["model"]\n'
                   'vim_mode_default = true\nx = 1\n[tui.other]\nstatus_line = []\n')

    def test_text_inside_strings_is_not_a_setting(self):
        original = 'model = "new"\nnotes = """\n[tui]\nmodel = "old"\n"""\n'
        self.check(original, original + '\n[tui]\nstatus_line = ["model"]\nvim_mode_default = true\n')

    def test_clashing_table_forms_fail(self):
        for original in ('tui.status_line = []\n', 'tui = { status_line = [] }\n'):
            with self.assertRaises(ValueError):
                codex.update_config(original, SHARED)


if __name__ == "__main__":
    unittest.main()
