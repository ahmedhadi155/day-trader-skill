import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, ".claude", "hooks"))
import board  # noqa: E402
import gate  # noqa: E402

GOOD = "---\nname: demo\ndescription: Writes a demo thing when the user asks for a demo of it.\n---\n\nDo the demo.\n"


class Board(unittest.TestCase):
    def setUp(self):
        self.old = board.ROOT
        board.ROOT = tempfile.mkdtemp()
        self.tasks = {}
        board.add(self.tasks, "demo", "a demo")
        board.start(self.tasks, "demo")
        self.write("drafts/demo/SKILL.md", GOOD)

    def tearDown(self):
        shutil.rmtree(board.ROOT)
        board.ROOT = self.old

    def write(self, rel, text):
        p = os.path.join(board.ROOT, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)

    def submitted(self):
        self.write("reports/demo.md", "PASS\n")
        board.submit(self.tasks, "demo")

    def test_full_path_to_published(self):
        self.submitted()
        board.approve(self.tasks, "demo")
        board.publish(self.tasks, "demo")
        self.assertTrue(os.path.isfile(os.path.join(board.ROOT, "skills", "demo", "SKILL.md")))
        self.assertEqual(self.tasks["demo"]["state"], "published")

    def test_no_report_no_submit(self):
        with self.assertRaises(board.Refused):
            board.submit(self.tasks, "demo")

    def test_no_publish_without_approval(self):
        self.submitted()
        with self.assertRaises(board.Refused):
            board.publish(self.tasks, "demo")

    def test_edit_after_submit_blocks_approval(self):
        self.submitted()
        self.write("drafts/demo/SKILL.md", GOOD + "more\n")
        with self.assertRaises(board.Refused):
            board.approve(self.tasks, "demo")

    def test_edit_after_approval_blocks_publish(self):
        self.submitted()
        board.approve(self.tasks, "demo")
        self.write("drafts/demo/extra.py", "print(1)\n")
        with self.assertRaises(board.Refused):
            board.publish(self.tasks, "demo")

    def test_checks_catch_bad_drafts(self):
        self.write("drafts/demo/SKILL.md", "---\nname: other\ndescription: short\nmodel: opus\n---\n\nx\n")
        self.assertEqual(len(board.check("demo")), 3)
        self.write("drafts/demo/SKILL.md", GOOD + "ghp_" + "a" * 36 + "\n")
        self.assertIn("secret", board.check("demo")[0])

    def test_bad_names_are_refused(self):
        for name in ("../x", "A", "a_b", "x" * 65):
            with self.assertRaises(board.Refused):
                board.add({}, name, "g")


class Gate(unittest.TestCase):
    def test_asks_before_approve_publish_and_push(self):
        for cmd in ("python3 tools/board.py approve demo", "python3 tools/board.py publish demo",
                    "git push -u origin skill/demo", "cp -r drafts/demo skills/demo"):
            self.assertTrue(gate.reason({"tool_name": "Bash", "tool_input": {"command": cmd}}), cmd)
        for f in ("/r/skills/demo/SKILL.md", "/r/board/tasks.json", "/r/.claude/settings.json"):
            self.assertTrue(gate.reason({"tool_name": "Write", "tool_input": {"file_path": f}}), f)

    def test_ordinary_work_is_not_interrupted(self):
        for event in ({"tool_name": "Bash", "tool_input": {"command": "python3 tools/board.py list"}},
                      {"tool_name": "Write", "tool_input": {"file_path": "/r/drafts/demo/SKILL.md"}}):
            self.assertIsNone(gate.reason(event))


class Published(unittest.TestCase):
    def test_every_published_skill_was_approved_as_it_is(self):
        tasks = board.load()
        folder = os.path.join(ROOT, "skills")
        for name in os.listdir(folder):
            if os.path.isdir(os.path.join(folder, name)):
                self.assertEqual(board.fingerprint(os.path.join(folder, name)), tasks[name].get("approved"), name)


if __name__ == "__main__":
    unittest.main()
