# -*- coding: utf-8 -*-
"""كل وظيفة بتثبّت المفكّك لازم تثبّت `av` بالإصدار اللي `requirements.txt` شايله.

`requirements.txt:7` بيقول السبب بنفسه: faster-whisper 1.2.1 بينادي
`av.open(..., metadata_errors="ignore")`، وav 19 شال الكلمة دي، فتثبيت غير
مثبّت بيجيب مكتبة الكود ما يقدرش يناديها. الحالتين اللي كانوا في الشجرة
اتصلحوا بإصدار مثبّت في ملفين، وده مش حارس: ملف تالت يتكتب بكرة بنفس الغلط
هيعدي.

الحارس بيقرا الشجرة: أي وظيفة بتسمّي faster-whisper في سطر تثبيت لازم تحمل
`av==<الإصدار>`، والإصدار بيتقرا من `requirements.txt` - مش مكتوب هنا تاني.
والوظيفة اللي بتثبّت من ملف متطلبات معفية، لأن التثبيت بيسافر مع الملف.
"""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, ".github", "workflows")


def av_version(root=ROOT):
    """الإصدار اللي `requirements.txt` بيحمله - المصدر الوحيد للحقيقة."""
    with open(os.path.join(root, "requirements.txt"), encoding="utf-8") as handle:
        for line in handle:
            if line.strip().startswith("av=="):
                return line.strip().split("==", 1)[1].strip()
    return None


def installs_the_decoder(text):
    """سطور بتثبّت المفكّك من pip مباشرة، مش من ملف متطلبات."""
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if "pip install" not in stripped:
            continue
        if "faster-whisper" not in stripped and "faster_whisper" not in stripped:
            continue
        if re.search(r"-r\s+\S*requirements", stripped):
            continue
        lines.append(stripped)
    return lines


def unpinned_workflows(texts, version):
    """(الملف, السطر) لكل تثبيت للمفكّك بلا تثبيت av بالإصدار الصح."""
    problems = []
    for name, text in sorted(texts.items()):
        for line in installs_the_decoder(text):
            if ("av==%s" % version) not in line and ("av==%s" % version) not in text:
                problems.append((name, line))
    return problems


def workflow_texts(directory=WORKFLOWS):
    texts = {}
    for path in sorted(glob.glob(os.path.join(directory, "*.yml"))):
        with open(path, encoding="utf-8") as handle:
            texts[os.path.basename(path)] = handle.read()
    return texts


class EveryWorkflowThatInstallsTheDecoderPinsAv(unittest.TestCase):
    def test_the_version_is_read_from_the_requirements_file(self):
        self.assertEqual("18.1.1", av_version(),
                         "requirements.txt no longer pins av, so there is nothing to hold")

    def test_no_workflow_in_the_tree_installs_the_decoder_without_the_pin(self):
        texts = workflow_texts()
        self.assertTrue(texts, "no workflows were read at all")
        problems = unpinned_workflows(texts, av_version())
        self.assertEqual([], problems,
                         "a workflow installs the decoder without pinning av to the "
                         "version requirements.txt carries: %r" % (problems,))

    def test_the_walk_finds_the_installs_it_is_checking(self):
        """حارس بيقول «كله مثبّت» وهو ما لقاش تثبيت واحد بيبقى أخضر وهو أعمى."""
        texts = workflow_texts()
        installs = [(name, line) for name, text in texts.items()
                    for line in installs_the_decoder(text)]
        self.assertGreater(len(installs), 0,
                           "no workflow in the tree installs the decoder directly any "
                           "more, so this guard is asserting nothing - either the filter "
                           "broke or the installs moved, and both need a person")

    def test_a_planted_workflow_without_the_pin_is_named(self):
        planted = {"planted.yml": "run: |\n  python -m pip install 'faster-whisper==1.2.1'\n"}
        problems = unpinned_workflows(planted, "18.1.1")
        self.assertEqual(1, len(problems))
        self.assertIn("planted.yml", problems[0][0])
        self.assertIn("faster-whisper", problems[0][1])

    def test_a_wrong_version_is_named_too(self):
        planted = {"planted.yml": "run: |\n  python -m pip install 'faster-whisper==1.2.1' 'av==19.2.0'\n"}
        self.assertEqual(1, len(unpinned_workflows(planted, "18.1.1")),
                         "a pin to the version that removed the keyword passed as pinned")

    def test_the_right_version_passes(self):
        planted = {"planted.yml": "run: |\n  python -m pip install 'faster-whisper==1.2.1' 'av==18.1.1'\n"}
        self.assertEqual([], unpinned_workflows(planted, "18.1.1"))

    def test_an_install_from_the_requirements_file_is_exempt(self):
        """التثبيت من الملف بيسافر مع الملف، والحارس مش بيطالب بتكراره."""
        planted = {"planted.yml": "run: |\n  python -m pip install -r requirements-win-py311.txt\n"}
        self.assertEqual([], unpinned_workflows(planted, "18.1.1"))


if __name__ == "__main__":
    unittest.main()
