# -*- coding: utf-8 -*-
"""حالة البند في QUEUE.md بتتقرا من الـpull request، مش بتتكتب بالإيد.

الملف بيقول عن نفسه إنه الحقيقة عن حالة كل بند. لما الحالة كانت بتتكتب بالإيد،
#499 اتدمج والسطر فضل OPEN. التست ده بيسأل السؤال اللي بيمنع ده: لو الـPR
مفتوح، هل السطر بيقول مفتوح؟ ولو اتقفل، هل بيتغيّر؟ واللي مش من شغل السكربت -
السطر الأحمر - بيفضل زي ما هو.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import queue_state  # noqa: E402


class TheStateComesFromThePullRequest(unittest.TestCase):
    def refresh(self, text, table):
        return queue_state.refresh(text, lambda number: table[number])

    def test_a_line_whose_state_carries_a_number_takes_the_state_github_gives(self):
        text = ("1. A merged item. **MERGED #497**\n"
                "2. An open item. **OPEN PR #505**\n"
                "3. A closed item. **CLOSED #501**\n")
        table = {497: "MERGED #497", 505: "OPEN PR #505", 501: "CLOSED #501"}
        self.assertEqual(
            "1. A merged item. **MERGED #497**\n"
            "2. An open item. **OPEN PR #505**\n"
            "3. A closed item. **CLOSED #501**\n",
            self.refresh(text, table))

    def test_a_numbered_line_with_nothing_of_its_own_is_not_a_row(self):
        """السطر المرقّم اللي مالهوش حالة ولا إشارة مش بند: بيتسيب زي ما هو."""
        text = "7. Nothing started yet.\n"
        self.assertEqual(text, self.refresh(text, {}))

    def test_a_list_item_beside_a_row_in_the_same_section_is_left_alone(self):
        """القرار على السطر، مش على القسم: بند فوق سطرين عاديين لا يلوّثهم."""
        text = ("## NOW\n\n"
                "1. A queue row. #497 **OPEN PR #497**\n"
                "2. Install it on Windows.\n"
                "3. Uninstall it and check the shortcuts are gone.\n")
        self.assertEqual(
            "## NOW\n\n"
            "1. A queue row. #497 **MERGED #497**\n"
            "2. Install it on Windows.\n"
            "3. Uninstall it and check the shortcuts are gone.\n",
            self.refresh(text, {497: "MERGED #497"}))

    def test_a_hash_number_is_a_reference_even_when_a_person_meant_an_ordinal(self):
        """`#1` إشارة لبند: أرقام issues والـpull requests تسلسل واحد، فالسطر ده بند.

        التكلفة مكتوبة هنا بدل ما تتخمّن: سطر في تشيك ليست فيه `#1` بمعنى الترتيب
        بياخد حالة برضه. الاختيار إن الإشارة تتفهم بالشكل ده، مش إن السكربت يخمّن
        النثر.
        """
        text = "2. Fix the #1 priority item.\n"
        self.assertEqual(text, self.refresh(text, {}))

    def test_the_real_files_checklist_is_untouched(self):
        """سطور التشيك ليست في QUEUE.md نفسه: القسم بيتقرا من عنوانه، مفيش حالة بتتكتب عليه."""
        import io, os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with io.open(os.path.join(root, "QUEUE.md"), encoding="utf-8") as handle:
            text = handle.read()

        def checklist(source):
            lines = source.split("\n")
            start = lines.index("## The trial checklist") + 1
            end = next(i for i in range(start, len(lines)) if lines[i].startswith("## "))
            return [line for line in lines[start:end] if line.strip()]

        before = checklist(text)
        self.assertTrue(before)
        refreshed = queue_state.refresh(text, lambda number: "MERGED #%d" % number)
        self.assertEqual(before, checklist(refreshed))

    def test_a_hand_written_red_is_left_alone(self):
        text = "9. A red one. **RED (the cancel test hangs on close)**\n"
        self.assertEqual(text, self.refresh(text, {}))

    def test_a_stale_state_is_replaced_and_running_twice_changes_nothing(self):
        once = self.refresh("4. A stale line. #499 **OPEN PR #499**\n", {499: "MERGED #499"})
        self.assertEqual("4. A stale line. #499 **MERGED #499**\n", once)
        self.assertEqual(once, self.refresh(once, {499: "MERGED #499"}))

    def test_the_number_survives_when_it_is_inside_the_state(self):
        """سطر مكتوب عليه حالة بالإيد: الرقم جوه الحالة، ولازم يفضل."""
        asked = []

        def lookup(number):
            asked.append(number)
            return "CLOSED #%d" % number

        self.assertEqual("5. Typed by hand. **CLOSED #499**\n",
                         queue_state.refresh("5. Typed by hand. **MERGED #499**\n", lookup))
        self.assertEqual([499], asked)

    def test_it_asks_about_the_number_the_state_declares(self):
        asked = []

        def lookup(number):
            asked.append(number)
            return "OPEN PR #%d" % number

        queue_state.refresh(
            "1. One. **OPEN PR #497**\n2. Two. **MERGED #505**\n3. Three.\n", lookup)
        self.assertEqual([497, 505], asked)

    def test_a_number_inside_a_sentence_is_a_reference(self):
        """رقم في نص الجملة مرجع: السطر بيغيّر اللي بند تاني بيعمله، مش هو البند.

        القاعدة القديمة كانت بتاخد أول رقم في السطر، فسطر بيقول إنه بيغيّر
        بند تاني كان بيتكتب عليه حالة البند التاني - والحالة اللي بتتكتب
        كانت عن حاجة السطر مش بيعملها.
        """
        asked = []

        def lookup(number):
            asked.append(number)
            return "MERGED #%d" % number

        self.assertEqual("3. Wait for #498 before landing #505.\n",
                         queue_state.refresh(
                             "3. Wait for #498 before landing #505.\n", lookup))
        self.assertEqual([], asked)

    def test_a_number_outside_the_state_declares_nothing(self):
        """رقم في آخر السطر مش إعلان: الإعلان هو الحالة اللي بتحمل الرقم."""
        asked = []

        def lookup(number):
            asked.append(number)
            return "OPEN PR #%d" % number

        self.assertEqual("4. Landing #506 next #506\n",
                         queue_state.refresh("4. Landing #506 next #506\n", lookup))
        self.assertEqual([], asked)

    def test_a_citation_at_the_end_of_the_line_without_a_full_stop(self):
        """الفرق بين الاستدعاء والإعلان مش علامة ترقيم: السطر ده مالوش رقم."""
        asked = []

        def lookup(number):
            asked.append(number)
            return "MERGED #%d" % number

        self.assertEqual("5. Waiting for #498 before landing #505\n",
                         queue_state.refresh(
                             "5. Waiting for #498 before landing #505\n", lookup))
        self.assertEqual([], asked)

    def test_a_numbered_list_that_carries_no_state_is_left_alone(self):
        """التشيك ليست بيتكتب فيها `1.` زي البنود، ومش بنود: تتسيب زي ما هي."""
        text = ("## NOW\n\n1. A row. **QUEUED**\n\n## The trial checklist\n\n"
                "1. Install it on Windows.\n2. Uninstall it.\n")
        self.assertEqual(text, self.refresh(text, {}))

    def test_a_row_that_cites_a_merged_pull_request_stays_queued(self):
        """بند لسه ما اتعملوش: بيسمّي الـPR اللي بيغيّر شغله، ومش بيبقى هو."""
        asked = []

        def lookup(number):
            asked.append(number)
            return "MERGED #%d" % number

        text = "37. It changes what the completeness change does, #498.\n"
        self.assertEqual(text, queue_state.refresh(text, lookup))
        self.assertEqual([], asked)

    def test_a_row_that_cites_an_issue_still_refreshes(self):
        """المرجع لـissue بيتسيب في مكانه، والسطر بيتحدّث من إعلانه هو."""
        asked = []

        def lookup(number):
            asked.append(number)
            return "OPEN PR #%d" % number

        text = "44. The red is #765 **MERGED #770**\n"
        self.assertEqual("44. The red is #765 **OPEN PR #770**\n",
                         queue_state.refresh(text, lookup))
        self.assertEqual([770], asked)

    def test_the_rest_of_the_file_is_untouched(self):
        text = ("# The queue\n\nSome prose about the order.\n\n## NOW\n\n"
                "1. An item. #497 **OPEN PR #497**\n")
        self.assertEqual("# The queue\n\nSome prose about the order.\n\n## NOW\n\n"
                         "1. An item. #497 **MERGED #497**\n",
                         self.refresh(text, {497: "MERGED #497"}))

    def test_a_hand_state_it_cannot_read_is_left_alone(self):
        """حالة مكتوبة بالإيد مش من الأربعة اللي بيكتبهم السكربت: بتفضل زي ما هي.

        `CLOSED as satisfied` مش `CLOSED #n`. لو السكربت شالها، البند اللي اتقفل
        بقصد يرجع QUEUED، والفرق في الديف بيبان زي ترتيب مش زي إعادة فتح شغل.
        """
        text = "9. A row closed by hand. **CLOSED as satisfied**\n"
        asked = []
        self.assertEqual(text, queue_state.refresh(
            text, lambda number: asked.append(number) or "QUEUED"))
        self.assertEqual([], asked)

    def test_a_hand_state_with_a_date_is_left_alone(self):
        text = "10. Closed on the day. **CLOSED, 31 December.**\n"
        self.assertEqual(text, queue_state.refresh(text, lambda number: "QUEUED"))

    def test_a_hand_state_on_a_row_that_cites_a_number_is_left_alone(self):
        """السطر ده بند فعلاً - جواه رقم - وحالته مكتوبة بالإيد، فمش بيتسأل عنها."""
        text = "11. It changes what #497 does. **FOUND, NOT YET FIXED.**\n"
        asked = []
        self.assertEqual(text, queue_state.refresh(
            text, lambda number: asked.append(number) or "MERGED #497"))
        self.assertEqual([], asked)

    def test_a_generated_state_beside_a_hand_state_is_still_refreshed(self):
        """الاستثناء على السطر اللي حالته مكتوبة بالإيد، مش على الملف."""
        text = ("12. A merged one. #497 **OPEN PR #497**\n"
                "13. A hand one. **CLOSED as satisfied**\n")
        self.assertEqual(
            "12. A merged one. #497 **MERGED #497**\n"
            "13. A hand one. **CLOSED as satisfied**\n",
            queue_state.refresh(text, lambda number: "MERGED #%d" % number))

    def test_the_real_file_keeps_every_hand_written_state(self):
        """الملف الحقيقي: كل سطر حالته مكتوبة بالإيد لازم يخرج زي ما دخل بالحرف."""
        import io, os, re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with io.open(os.path.join(root, "QUEUE.md"), encoding="utf-8") as handle:
            text = handle.read()
        generated = re.compile(
            r"\*\*(?:QUEUED|OPEN PR #\d+|MERGED #\d+|CLOSED #\d+|RED \([^)]*\))\*\*\s*$")
        hand = [line for line in text.split("\n")
                if re.match(r"^\d+\. ", line) and line.rstrip().endswith("**")
                and not generated.search(line.rstrip())]
        self.assertTrue(hand, "the file has hand states; this case would be empty otherwise")
        refreshed = queue_state.refresh(text, lambda number: "MERGED #%d" % number)
        after = refreshed.split("\n")
        for line in hand:
            self.assertIn(line, after, "a hand state was rewritten: %r" % line[:80])


class GithubIsAskedAndAnswered(unittest.TestCase):
    """الوظيفة الوحيدة اللي بتكلم GitHub - متختبرة على ردود مسجلة.

    refresh() بتاخد جدول جاهز، فكل التستات اللي فوق بتعدي لو github() نفسها
    بتغلط. الفرق بين مقفول ومتدمج موجود هنا وبس، والملف ده اللي بيفضل أمين
    على حالة القائمة - فلازم يتسأل عن الحالتين.
    """

    class Response(object):
        def __init__(self, payload):
            import json
            self.payload = json.dumps(payload).encode("utf-8")

        def read(self):
            return self.payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def ask(self, issue, pull=None, token="t"):
        import queue_state
        asked = []

        def urlopen(request, timeout=None):
            asked.append(request.full_url)
            if request.full_url.endswith("/pulls/1") or "/pulls/" in request.full_url:
                return self.Response(pull or {})
            return self.Response(issue)

        original = queue_state.urllib.request.urlopen
        queue_state.urllib.request.urlopen = urlopen
        try:
            answer = queue_state.github("owner/repo", 1, token)
        finally:
            queue_state.urllib.request.urlopen = original
        return answer, asked

    def test_an_open_pull_request_reads_open(self):
        answer, asked = self.ask({"state": "open", "pull_request": {"url": "x"}})
        self.assertEqual("OPEN PR #1", answer)
        self.assertEqual(1, len(asked), "an open pull request does not need the second question")

    def test_a_merged_pull_request_reads_merged(self):
        answer, _ = self.ask({"state": "closed", "pull_request": {"url": "x"}},
                             {"merged": True})
        self.assertEqual("MERGED #1", answer)

    def test_a_pull_request_closed_without_merging_reads_closed(self):
        """الحالة اللي مالهاش سابقة في تاريخ المستودع: مقفول من غير دمج."""
        answer, _ = self.ask({"state": "closed", "pull_request": {"url": "x"}},
                             {"merged": False})
        self.assertEqual("CLOSED #1", answer)

    def test_a_closed_issue_that_is_not_a_pull_request_is_refused(self):
        with self.assertRaises(SystemExit) as caught:
            self.ask({"state": "open"})
        self.assertIn("not a pull request", str(caught.exception))

    def test_no_token_is_refused_before_anything_is_asked(self):
        import os
        import queue_state
        kept = {name: os.environ.get(name) for name in ("GITHUB_TOKEN", "GH_TOKEN")}
        try:
            for name in kept:
                os.environ.pop(name, None)
            with self.assertRaises(SystemExit) as caught:
                queue_state.main([])
            self.assertIn("token", str(caught.exception))
        finally:
            for name, value in kept.items():
                if value is not None:
                    os.environ[name] = value


if __name__ == "__main__":
    unittest.main()
