from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import Client, SimpleTestCase
from django.urls import reverse

from apps.coding.executor import execute_raw, run_against_tests
from apps.coding.models import CodeSubmission, CodingTask, TestCase
from apps.coding.services import TaskLockedError, assert_task_unlocked, submit_solution
from apps.gamification.models import UserXP
from apps.lessons.models import UserProgress

from .base import DualDBTestCase, make_course, make_lesson, make_user


class CodingExecutionTests(DualDBTestCase):
    def _task(self, language="python", tests=None, fixture="", solution="print(1)", slug=None):
        user = make_user()
        course = make_course(language=language)
        lesson = make_lesson(course)
        UserProgress.objects.create(
            user_uuid=user.uuid,
            lesson=lesson,
            theory_completed=False,
            quiz_passed=True,
        )
        task = CodingTask.objects.create(
            lesson=lesson,
            slug=slug or f"task-{language}",
            title=f"Test {language}",
            description="Implement the function.",
            difficulty="easy",
            language=language,
            starter_code="",
            solution_code=solution,
            xp_reward=50,
            order=1,
            fixture_sql=fixture,
            time_limit_seconds=5,
        )
        if tests is not None:
            for index, (test_input, expected) in enumerate(tests, start=1):
                TestCase.objects.create(
                    task=task,
                    name="Sample" if index == 1 else f"Hidden {index}",
                    input_data=test_input,
                    expected_output=expected,
                    is_hidden=index != 1,
                    order=index,
                )
        return user, task

    def test_python_solution_passes_reference_tests_and_xp_is_not_duplicated(self):
        user, task = self._task(
            tests=[("2", "4"), ("3", "6"), ("5", "10")],
            solution="n = int(input())\nprint(n * 2)\n",
        )
        submission = submit_solution(user.uuid, task, task.solution_code, "127.0.0.1")
        self.assertEqual(submission.status, CodeSubmission.Status.PASSED)
        self.assertEqual(submission.passed_count, 3)
        self.assertEqual(submission.total_count, 3)
        xp = UserXP.objects.get(user_uuid=user.uuid)
        self.assertEqual(xp.total_xp, 50)
        second = submit_solution(user.uuid, task, task.solution_code, "127.0.0.1")
        self.assertEqual(second.status, CodeSubmission.Status.PASSED)
        xp.refresh_from_db()
        self.assertEqual(xp.total_xp, 50)
        hidden = [row for row in submission.test_results if row["hidden"]]
        self.assertTrue(hidden)
        for row in hidden:
            self.assertNotIn("expected", row)
            self.assertNotIn("actual", row)

    def test_javascript_solution_runs_in_isolated_process(self):
        user, task = self._task(
            language="javascript",
            tests=[("2", "4"), ("7", "14")],
            solution="const fs = require('fs');\nconst n = Number(fs.readFileSync(0, 'utf8').trim());\nconsole.log(n * 2);\n",
        )
        submission = submit_solution(user.uuid, task, task.solution_code)
        self.assertEqual(submission.status, CodeSubmission.Status.PASSED, submission.stderr)
        self.assertEqual(submission.passed_count, 2)

    def test_sql_solution_uses_per_test_fixture_and_is_read_only(self):
        fixture_a = "CREATE TABLE items (name TEXT); INSERT INTO items VALUES ('Ali'), ('Laylo');"
        fixture_b = "CREATE TABLE items (name TEXT); INSERT INTO items VALUES ('Sardor'), ('Bek');"
        user, task = self._task(
            language="sql",
            tests=[(fixture_a, "Ali\nLaylo"), (fixture_b, "Bek\nSardor")],
            fixture=fixture_a,
            solution="SELECT name FROM items ORDER BY name;",
        )
        submission = submit_solution(user.uuid, task, task.solution_code)
        self.assertEqual(submission.status, CodeSubmission.Status.PASSED, submission.stderr)
        self.assertEqual(submission.passed_count, 2)
        malicious = execute_raw("sql", "DELETE FROM items;", fixture_sql=fixture_a)
        self.assertNotEqual(malicious.exit_code, 0)

    def test_locked_task_rejects_submission(self):
        user = make_user(username="locked_user")
        course = make_course()
        lesson = make_lesson(course)
        task = CodingTask.objects.create(
            lesson=lesson,
            slug="locked-task",
            title="Locked",
            description="Locked task",
            difficulty="easy",
            language="python",
            starter_code="",
            solution_code="print(1)",
            order=1,
        )
        with self.assertRaises(TaskLockedError):
            assert_task_unlocked(user.uuid, task)

    def test_timeout_is_enforced(self):
        result = execute_raw("python", "while True:\n    pass\n", timeout=1)
        self.assertTrue(result.timed_out)

    def test_api_rejects_anonymous_and_allows_authenticated_playground_run(self):
        response = Client().post(
            reverse("coding:api_run"),
            data='{"language":"python","code":"print(2+2)"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)
        user = make_user(username="api_user")
        client = Client()
        client.force_login(user)
        response = client.post(
            reverse("coding:api_run"),
            data='{"language":"python","code":"print(2+2)"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.content[:500])
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertIn("4", payload["result"]["stdout"])


class BrowserRunnerCompatibilityTests(SimpleTestCase):
    def test_browser_javascript_worker_supports_fs_stdin_require(self):
        worker = (
            Path(settings.BASE_DIR) / "static" / "runner" / "workers" / "javascript.js"
        ).read_text(encoding="utf-8")
        editor = (Path(settings.BASE_DIR) / "static" / "js" / "editor.js").read_text(
            encoding="utf-8"
        )
        self.assertIn("globalThis.require", worker)
        self.assertIn("readFileSync", worker)
        self.assertIn("browserJsCompat", editor)

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not installed")

        user_code = """const fs = require('fs');
const n = Number(fs.readFileSync(0, 'utf8').trim());
let count = 0;
if (n >= 2) {
  const isPrime = new Uint8Array(n + 1).fill(1);
  isPrime[0] = 0;
  isPrime[1] = 0;
  for (let i = 2; i * i <= n; i++) {
    if (isPrime[i]) for (let j = i * i; j <= n; j += i) isPrime[j] = 0;
  }
  for (let i = 2; i <= n; i++) if (isPrime[i]) count++;
}
console.log(count);"""
        source = worker.replace(
            '/* INPUT_DATA */ ""', json.dumps("11")
        ).replace("/* USER_CODE */", user_code)
        harness = (
            "const vm = require('vm');\n"
            f"const source = {json.dumps(source)};\n"
            "const messages = [];\n"
            "const sandbox = {\n"
            "  self: { postMessage: (data) => messages.push(data) },\n"
            "  performance: { now: () => 1 },\n"
            "  console, Promise, TextEncoder, Uint8Array, Error,\n"
            "};\n"
            "sandbox.globalThis = sandbox;\n"
            "vm.createContext(sandbox);\n"
            "vm.runInContext(source, sandbox);\n"
            "setTimeout(() => { console.log(JSON.stringify(messages)); process.exit(0); }, 100);\n"
        )
        with tempfile.NamedTemporaryFile(
            "w", suffix=".js", delete=False, encoding="utf-8"
        ) as handle:
            handle.write(harness)
            path = Path(handle.name)
        try:
            output = subprocess.check_output(
                [node, str(path)], text=True, timeout=15
            ).strip()
        finally:
            path.unlink(missing_ok=True)
        result = json.loads(output)[0]
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["stdout"].strip(), "5")
        self.assertEqual(result["stderr"], "")
