import ast
import unittest
from pathlib import Path


MODERATION_SOURCE = Path(__file__).resolve().parents[1] / "commands" / "moderation.py"


class DiscordPythonRemovalTests(unittest.TestCase):
    def test_moderation_has_no_botpython_command_or_exec_sink(self):
        tree = ast.parse(MODERATION_SOURCE.read_text(encoding="utf-8"))
        command_names = [
            keyword.value.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "command"
            for keyword in node.keywords
            if keyword.arg == "name" and isinstance(keyword.value, ast.Constant)
        ]
        exec_calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "exec"
        ]

        self.assertNotIn("botpython", command_names)
        self.assertEqual(exec_calls, [])


if __name__ == "__main__":
    unittest.main()
