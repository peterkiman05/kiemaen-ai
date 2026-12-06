import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.tool_registry import execute_tool


class ToolRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "kiemaen-test.db"
        self.patch = patch("core.auth.DB_PATH", self.db_path)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def test_task_tools_are_scoped_to_the_signed_in_account(self):
        created, changed = execute_tool("create_task", {"title": "  Pay   rent  "}, 11)
        self.assertTrue(changed)
        self.assertEqual(created["message"], "Added to your planner: Pay rent")
        other_user, _ = execute_tool("list_tasks", {}, 22)
        owner, _ = execute_tool("list_tasks", {}, 11)
        self.assertEqual(other_user["tasks"], [])
        self.assertEqual(owner["tasks"][0]["title"], "Pay rent")
        completed, changed = execute_tool("complete_task", {"task_id": owner["tasks"][0]["id"]}, 11)
        self.assertTrue(changed)
        self.assertTrue(completed["ok"])

    def test_guest_and_invalid_arguments_are_rejected(self):
        guest, changed = execute_tool("create_task", {"title": "No"}, 0)
        self.assertFalse(guest["ok"])
        self.assertFalse(changed)
        invalid, changed = execute_tool("create_task", {"title": "   "}, 11)
        self.assertFalse(invalid["ok"])
        self.assertFalse(changed)

    def test_unknown_tools_are_not_executable(self):
        result, changed = execute_tool("run_shell", {"command": "echo unsafe"}, 11)
        self.assertFalse(result["ok"])
        self.assertFalse(changed)


if __name__ == "__main__":
    unittest.main()
