# -*- coding: utf-8 -*-
"""اختيار الهوية المتجرّبة، من باب الأداة نفسه.

الخطوة في الـworkflow بتنادي `python3 tools/merge_tree_gate.py --choose-identity`
بس؛ فالاختبارات بتنادي نفس الباب بنفس الشكل: subprocess على الـinterpreter
اللي بيشغّل الملف، والأجاوب من كود الخروج والخرج. مفيش shell، مفيش أمر مزيّف،
مفيش fixtures، ومفيش اعتماد على PATH، فالحالات بتشتغل على أي منصة.

اللي بيفضل غير متجرّب سطر واحد: إن الخطوة الـbash بتنادي الأداة. ده اللي
أول نزول على main بيثبته.

الشجرة والأبوين بترتيبهم هما اللي بيقولوا إيه اللي اتقاس؛ الكوميت مش داخل،
لأنه بيتغيّر لما الـmerge ref يتبنى تاني من غير ما يتغيّر المقاس (d9987c9e:
60149e3b وc91368e0، شجرة واحدة، وهي اللي نزلت).
"""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(HERE, "tools", "merge_tree_gate.py")
WORKFLOW = os.path.join(HERE, ".github", "workflows", "quality-gates.yml")

BASE = "5" * 40
HEAD = "3" * 40
TREE = "4" * 40


def identity(tree=TREE, parents=None, commit=None):
    return {"commit": commit or "6" * 40, "tree": tree,
            "parents": list(parents or [BASE, HEAD])}


def choose(*records):
    """باب الأداة زي ما الخطوة بتستدعيه: (كود الخروج، الخرج، الخطأ)."""
    args = [sys.executable, TOOL, "--choose-identity"]
    args += [json.dumps(record, sort_keys=True, separators=(",", ":"))
             for record in records]
    args += ["--candidates-count", str(len(records))]
    done = subprocess.run(args, capture_output=True, text=True)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


class TheChosenIdentityIsTheOneTheyAgreeOn(unittest.TestCase):

    def test_the_same_tree_and_parents_agree_even_with_different_commits(self):
        """runين على نفس الرأس: الـmerge ref اتبنى تاني، فالكوميت مختلف والمقاس واحد."""
        status, out, err = choose(identity(commit="6" * 40), identity(commit="c" * 40))
        self.assertEqual(0, status, "two runs that measured one tree were refused: %s" % err)
        self.assertEqual(identity(commit="6" * 40), json.loads(out),
                         "the tool chose something other than the first identity")

    def test_a_different_tree_is_refused(self):
        status, out, err = choose(identity(), identity(tree="0" * 40))
        self.assertNotEqual(0, status, "two different trees were accepted")
        self.assertEqual("", out, "a refusal printed a choice")
        self.assertIn("measured different things", err)

    def test_a_different_parent_is_refused(self):
        status, out, err = choose(identity(), identity(parents=[BASE, "9" * 40]))
        self.assertNotEqual(0, status, "two different parent sets were accepted")
        self.assertIn("measured different things", err)

    def test_the_parents_in_another_order_are_refused(self):
        """الترتيب جزء من اللي اتقاس: [a, b] مش [b, a]."""
        status, out, err = choose(identity(), identity(parents=[HEAD, BASE]))
        self.assertNotEqual(0, status, "the parents in the other order were accepted")
        self.assertIn("measured different things", err)

    def test_one_parent_is_not_an_identity(self):
        status, out, err = choose(identity(parents=[BASE]))
        self.assertNotEqual(0, status, "an identity with one parent was accepted")
        self.assertIn("exactly two", err)

    def test_no_tree_is_not_an_identity(self):
        status, out, err = choose({"commit": "6" * 40, "parents": [BASE, HEAD]})
        self.assertNotEqual(0, status, "an identity with no tree was accepted")
        self.assertIn("tree", err)

    def test_parents_as_a_string_are_not_an_identity(self):
        status, out, err = choose({"commit": "6" * 40, "tree": TREE,
                                   "parents": "%s,%s" % (BASE, HEAD)})
        self.assertNotEqual(0, status, "parents as a string were accepted")
        self.assertIn("not a list", err)

    def test_a_tree_that_is_not_an_id_is_not_an_identity(self):
        status, out, err = choose(identity(tree=12345))
        self.assertNotEqual(0, status, "a tree that is not an id was accepted")
        self.assertIn("forty-character", err)

    def test_a_candidate_that_is_not_json_is_refused(self):
        args = [sys.executable, TOOL, "--choose-identity", "not json",
                "--candidates-count", "1"]
        done = subprocess.run(args, capture_output=True, text=True)
        self.assertNotEqual(0, done.returncode, "a candidate that is not JSON was accepted")
        self.assertIn("not JSON", done.stderr)

    def test_no_candidates_is_refused(self):
        """مفيش مرشحين: الباب بيرفض ما يستقبلش نداء من غير قيم، ما بيدّعيش اتفاق."""
        done = subprocess.run([sys.executable, TOOL, "--choose-identity",
                               "--candidates-count", "0"],
                              capture_output=True, text=True)
        self.assertNotEqual(0, done.returncode, "an empty candidate list was accepted")
        self.assertEqual("", done.stdout.strip(), "the tool printed a choice with no candidates")
        self.assertIn("at least one", done.stderr)


class TheStepAsksTheToolForTheDecision(unittest.TestCase):
    """حالة توصيل واحدة، نصّية: بتقرا سطر النداء نفسه، ما بتدورش على العلم.

    دي السطر اللي مفيش حالة بتشغّله؛ اللي بيشغّله نزول حقيقي للـworkflow.
    """

    def setUp(self):
        with open(WORKFLOW, encoding="utf-8") as handle:
            self.text = handle.read()
        self.lines = self.text.splitlines()

    def calls(self):
        """السطور اللي بتنادي الأداة فعلًا: من غير تعليق ومن غير echo."""
        out = []
        for line in self.lines:
            stripped = line.strip()
            # تعليق في آخر السطر مش نداء: بنقطع عند أول " #" قبل ما ندور على العلم.
            code = stripped.split(" #")[0].strip()
            if "--choose-identity" not in code:
                continue
            if code.startswith("#") or code.startswith("echo"):
                continue
            out.append(code)
        return out

    def test_the_step_asks_for_the_choice_and_defaults_to_gh(self):
        calls = self.calls()
        self.assertEqual(1, len(calls),
                         "expected one call into the tool, found %d: %r" % (len(calls), calls))
        call = calls[0]
        # الأداة نفسها: مسارها في الريبو، مش أداة تانية بنفس العلم.
        self.assertIn("tools/merge_tree_gate.py", call,
                      "the step calls something that is not the gate tool: %s" % call)
        self.assertIn("python3", call,
                      "the step does not run the tool through python3: %s" % call)
        # الأمر الفرعي، والقيم اللي بتتبعت له كوسائط.
        self.assertLess(call.index("tools/merge_tree_gate.py"), call.index("--choose-identity"),
                        "the flag is not passed to the tool: %s" % call)
        self.assertIn('"${SUMMARIES[@]}"', call,
                      "the identities are not passed as arguments: %s" % call)
        # الرفض اللي بيرجع من الأداة هو اللي بيتنشر، مش نص من عند الخطوة.
        self.assertIn('REFUSAL="$chosen', self.text,
                      "the tool's own reason is not what the step reports")
        self.assertIn('GH="${SUBFLOW_GH:-gh}"', self.text,
                      "the step does not default to gh when SUBFLOW_GH is unset")
        self.assertIn('echo "gh executable: $GH"', self.text,
                      "the step does not log the executable it used")

    def test_the_carriage_return_is_stripped_at_every_parse_point(self):
        strips = [line for line in self.lines if "tr -d '\\r'" in line]
        self.assertGreaterEqual(len(strips), 3,
                                "fewer than three parse points strip the carriage return: %d"
                                % len(strips))
        joined = "\n".join(strips)
        self.assertIn("head.sha", joined, "the head sha is parsed without the strip")
        self.assertIn(".[0].number", joined, "the pull request number is parsed without the strip")


if __name__ == "__main__":
    unittest.main()
