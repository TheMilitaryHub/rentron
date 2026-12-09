import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ServerExportRegistrationTests(unittest.TestCase):
    def test_admin_only_command_is_loaded(self):
        bot_source = (ROOT / "bot.py").read_text(encoding="utf-8")
        self.assertIn('await bot.load_extension("commands.server_export")', bot_source)

        tree = ast.parse((ROOT / "commands" / "server_export.py").read_text(encoding="utf-8"))
        functions = [node for node in ast.walk(tree) if isinstance(node, ast.AsyncFunctionDef) and node.name == "server_export"]
        self.assertEqual(len(functions), 1)
        decorators = [ast.unparse(node) for node in functions[0].decorator_list]
        self.assertIn("app_commands.checks.has_permissions(administrator=True)", decorators)
        self.assertIn("app_commands.default_permissions(administrator=True)", decorators)


if __name__ == "__main__":
    unittest.main()
