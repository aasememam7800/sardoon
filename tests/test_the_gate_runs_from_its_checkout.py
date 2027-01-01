# -*- coding: utf-8 -*-
"""البوابة لازم تقرر وهي شغالة من الملفات اللي الـworkflow بيسحبها وبس.

الحارسين اللي قبل ده بيقروا نص: واحد بيقارن الاستيرادات المكتوبة في أول
`verdict_record.py` بالقايمة، والتاني بيقارن مسارات الملفات اللي البوابة
بتفتحها. الاتنين كانوا أخضر يوم #632، والبوابة وقعت في Actions على
`ModuleNotFoundError: No module named 'brand'` قبل ما تقرر أي حاجة.

الاختبار ده بيعمل اللي الـworkflow بيعمله بالظبط: مجلد فيه المسارات اللي
الـsparse checkout بيسحبها وبس، ومنه بيشغّل البوابة كبرنامج حقيقي. لو ناقص
موديول - أو ملف البوابة بتفتحه في وقت التشغيل - البوابة بتقع قبل ما تكتب
قرار، والاختبار بيفشل بنفس الرسالة اللي ظهرت في الـrun. الحارس الاستاتيكي
بيمسك اللي حد افتكره؛ ده بيمسك اللي محدش افتكره.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "verdict-gate.yml")

REPO = "aasememam7800/sardoon"
HEAD = "1" * 40
BASE = "2" * 40
PULL = 7


def sparse_paths(workflow=WORKFLOW):
    """القايمة من الـworkflow نفسه، مش من نسخة مكتوبة بالإيد هنا."""
    with open(workflow, encoding="utf-8") as handle:
        text = handle.read()
    match = re.search(r"sparse-checkout: \|\n((?:\s{12}\S.*\n)+)", text)
    assert match, "the workflow has no sparse-checkout block to read"
    return [line.strip() for line in match.group(1).splitlines() if line.strip()]


class FakeGitHub(BaseHTTPRequestHandler):
    """اللي البوابة بتطلبه عشان توصل لقرار، من غير شبكة.

    الحاجات اللي بتتقري على الـhead بيرجع فيها صفر فحوص ومفيش ريكوردات،
    فالقرار بيطلع محجوب - والاختبار مش بيسأل إنه يعدّي، بيسأل إنه **يتقرر**.
    """

    routes = {}

    def do_GET(self):
        path = self.path.split("?")[0]
        body = self.routes.get(path)
        if body is None:
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"message":"Not Found"}')
            return
        payload = json.dumps(body).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *_args):
        pass


class TheGateRunsFromItsCheckout(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="sparse-gate-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def build_the_checkout(self, workflow=WORKFLOW):
        """مجلد فيه المسارات اللي الـworkflow بيسحبها، وبس."""
        paths = sparse_paths(workflow)
        for relative in paths:
            source = os.path.join(ROOT, relative)
            self.assertTrue(os.path.exists(source),
                            "the workflow checks out %s, which is not in the tree"
                            % relative)
            target = os.path.join(self.root, relative)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target)
        return paths

    def start_the_api(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
        thread = threading.Thread(target=server.serve_forever)
        thread.daemon = True
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return "http://127.0.0.1:%d" % server.server_address[1]

    def run_the_gate(self, workflow=WORKFLOW):
        self.build_the_checkout(workflow)
        base_url = self.start_the_api()
        FakeGitHub.routes = {
            "/repos/%s/pulls/%d" % (REPO, PULL): {
                "number": PULL,
                "created_at": "2026-12-26T10:00:00Z",
                "head": {"sha": HEAD},
                "base": {"ref": "main"},
            },
            "/repos/%s/git/ref/heads/main" % REPO: {"object": {"sha": BASE}},
            "/repos/%s/issues/%d/comments" % (REPO, PULL): [],
            "/repos/%s/commits/%s/check-runs" % (REPO, HEAD): {
                "total_count": 0, "check_runs": []},
            # The commit itself, because the gate reads when the head was made:
            # a record cannot be issued before the code it judges existed. A
            # fake that answers only the check-runs route turns that read into
            # a 404 and the gate process dies - which is a red about the fake,
            # not about the rule.
            "/repos/%s/commits/%s" % (REPO, HEAD): {
                "commit": {"committer": {"date": "2020-01-01T00:00:00Z"}}},
        }
        event = os.path.join(self.root, "event.json")
        with open(event, "w", encoding="utf-8") as handle:
            json.dump({"pull_request": {
                "number": PULL,
                "created_at": "2026-12-26T10:00:00Z",
                "head": {"sha": HEAD},
                "base": {"ref": "main"},
            }}, handle)
        decision = os.path.join(self.root, "verdict-decision.json")
        env = dict(os.environ)
        env.update({
            "GITHUB_API_URL": base_url,
            "GITHUB_TOKEN": "not-a-real-token",
            "GITHUB_BASE_REF": "main",
            "GITHUB_REPOSITORY": REPO,
        })
        env.pop("PYTHONPATH", None)
        process = subprocess.run(
            [sys.executable, os.path.join("tools", "verdict_gate.py"),
             "--event", event,
             "--event-name", "pull_request_target",
             "--repo", REPO,
             "--decision", decision],
            cwd=self.root, env=env, capture_output=True, text=True, timeout=120)
        return process, decision

    def test_the_gate_decides_from_the_files_the_workflow_fetches(self):
        process, decision = self.run_the_gate()
        output = (process.stdout or "") + (process.stderr or "")
        self.assertNotIn(
            "ModuleNotFoundError", output,
            "the gate could not even import from its own checkout:\n%s" % output)
        self.assertEqual(
            0, process.returncode,
            "the gate did not reach a decision from the sparse checkout:\n%s"
            % output)
        self.assertTrue(os.path.exists(decision),
                        "the gate ran but wrote no decision:\n%s" % output)
        with open(decision, encoding="utf-8") as handle:
            written = json.load(handle)
        # صف واحد بيتنشر. القرار في الملف لسه ممكن يشيل طبقة readiness،
        # والبوابة مش بتنشرها - والحالة دي بتقيس اللي بيتكتب.
        for layer in ("code",):
            entry = written["layers"][layer]
            self.assertIsInstance(entry["passed"], bool,
                                  "%s has no verdict" % layer)
            self.assertTrue(entry["reason"],
                            "%s decided with no reason, which is the empty "
                            "decision the workflow publishes as a failure" % layer)

    def test_a_module_the_checkout_does_not_fetch_stops_the_gate(self):
        """الاتجاه التاني: نفس الشغل على قايمة ناقصة لازم يقع.

        ده اللي حصل على #632. من غيره، الاختبار اللي فوق يعدّي على قايمة
        ناقصة برضه لو البوابة ما كانتش بتستورد الناقص - وده مش دليل.
        """
        with open(WORKFLOW, encoding="utf-8") as handle:
            text = handle.read()
        stripped = re.sub(r"\n\s*tools/verdict_record\.py", "", text, count=1)
        self.assertNotEqual(text, stripped, "the workflow does not check out "
                                            "tools/verdict_record.py at all")
        original = os.path.join(self.root, "verdict-gate.yml")
        with open(original, "w", encoding="utf-8") as handle:
            handle.write(stripped)
        process, _decision = self.run_the_gate(workflow=original)
        self.assertNotEqual(
            0, process.returncode,
            "the gate decided from a checkout that is missing a module it "
            "imports, so this test proves nothing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
