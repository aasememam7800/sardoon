# -*- coding: utf-8 -*-
"""العدد اللي الخطوة عدّته هو اللي بيوصل، مش أقل.

الخطوة بتعدّ المرشحين ($CANDIDATES) وبتبعت هوياتهم. لو اتبعت أقل من العدد،
الأداة كانت بتختار من اللي وصل وتقول اتفاق: مقارنة بين مرشحين اتحوّلت لمقارنة
مرشح واحد، ومافيش حاجة بتقول إن ده حصل. الحالات هنا بتضرب الباب نفسه:
`--choose-identity` مع `--candidates-count`، والحكم من كود الخروج والخرج.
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


def identity(commit, tree=TREE, parents=None):
    return {"commit": commit, "tree": tree, "parents": list(parents or [BASE, HEAD])}


def choose(records, count=None):
    args = [sys.executable, TOOL, "--choose-identity"]
    args += [json.dumps(r, sort_keys=True, separators=(",", ":")) for r in records]
    if count is not None:
        args += ["--candidates-count", str(count)]
    done = subprocess.run(args, capture_output=True, text=True)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


class ASubsetIsNotTheSet(unittest.TestCase):

    def test_one_identity_for_two_candidates_is_refused(self):
        """الشكل اللي ما بيفشلش: الخطوة عدّت ٢ وبعتت ١، والأداة كانت بتقول اتفاق."""
        status, out, err = choose([identity("6" * 40)], count=2)
        self.assertNotEqual(0, status, "one identity was accepted as two candidates")
        self.assertEqual("", out, "a subset printed a record as if it were the agreement")
        self.assertIn("1 of 2", err, "the refusal does not say how many arrived of how many")
        self.assertIn("subset", err)

    def test_every_identity_for_every_candidate_proceeds(self):
        status, out, err = choose([identity("6" * 40), identity("c" * 40)], count=2)
        self.assertEqual(0, status, "a complete set was refused: %s" % err)
        self.assertEqual(identity("6" * 40), json.loads(out))

    def test_more_identities_than_candidates_is_refused(self):
        status, out, err = choose([identity("6" * 40), identity("c" * 40)], count=1)
        self.assertNotEqual(0, status, "more identities than candidates was accepted")
        self.assertIn("2 of 1", err)

    def test_a_count_that_is_not_a_number_is_refused(self):
        args = [sys.executable, TOOL, "--choose-identity",
                json.dumps(identity("6" * 40)), "--candidates-count", "two"]
        done = subprocess.run(args, capture_output=True, text=True)
        self.assertNotEqual(0, done.returncode, "a non-numeric count was accepted")
        self.assertIn("not a number", done.stderr,
                      "the refusal does not say the count is not a number")

    def test_a_negative_count_is_refused(self):
        status, out, err = choose([identity("6" * 40)], count=-1)
        self.assertNotEqual(0, status, "a negative count was accepted")
        self.assertIn("negative", err)

    def test_no_count_with_identities_is_refused(self):
        """من غير العدد الأداة ما تعرفش إذا كان اللي وصل هو الكل، فبترفض."""
        status, out, err = choose([identity("6" * 40)])
        self.assertNotEqual(0, status, "identities with no count were accepted")
        self.assertIn("needs --candidates-count", err,
                      "the refusal does not say the count is required")


class TheStepPassesTheCountItMade(unittest.TestCase):

    def test_the_call_carries_the_candidate_count(self):
        with open(WORKFLOW, encoding="utf-8") as handle:
            text = handle.read()
        calls = []
        for line in text.splitlines():
            code = line.strip().split(" #")[0].strip()
            if "--choose-identity" in code and not code.startswith(("echo", "#")):
                calls.append(code)
        self.assertEqual(1, len(calls), "expected one call, found %d: %r" % (len(calls), calls))
        self.assertIn("--candidates-count", calls[0],
                      "the step does not tell the tool how many candidates it counted")
        self.assertIn('"$CANDIDATES"', calls[0],
                      "the count passed is not the one the step made")


if __name__ == "__main__":
    unittest.main()
