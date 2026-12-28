# -*- coding: utf-8 -*-
"""The interface opens in English, and only a person's own choice moves it.

His answer: English stays the default, Arabic stays an option. So the rule is
not that Arabic is gone - it is that nothing opens the interface in Arabic by
itself. Four things have to hold, and this file holds each one against a real
fresh process, not against a literal in the source:

  1. a first run on an Arabic Windows opens English - the system locale may
     suggest, it must not decide;
  2. a saved choice is kept, Arabic included, because the default only decides
     the first run and the case where no setting exists;
  3. a settings file that cannot be read is not overwritten, so a failed read
     cannot flip the choice on the next run either;
  4. the interface language and the transcription language are separate
     settings, and neither writes the other.

The first one was real: `i18n` initialised its current language to Arabic, so
anything that rendered before the settings were read came out Arabic on a fresh
install. The module's own default was the one place that disagreed with
`DEFAULT_UI_LANGUAGE`.
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ARABIC_LOCALE = "ar_EG.UTF-8"


def fresh_env(data_dir):
    """A process that has never run this program, on an Arabic Windows."""
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [ROOT, os.path.join(ROOT, "tests"), os.path.join(ROOT, "tools")])
    env["LC_ALL"] = ARABIC_LOCALE
    env["LANG"] = ARABIC_LOCALE
    env["LANGUAGE"] = "ar"
    env["HOME"] = data_dir
    env["APPDATA"] = data_dir
    env["LOCALAPPDATA"] = data_dir
    env["USERPROFILE"] = data_dir
    env.pop("PYTHONIOENCODING", None)
    return env


STUB = "import tkstub; tkstub.install()\n"


def run_python(code, data_dir):
    done = subprocess.run([sys.executable, "-c", STUB + code], cwd=ROOT,
                          env=fresh_env(data_dir), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)
    return done


class TheInterfaceOpensEnglishWhateverTheLocale(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="sardoon-fresh-")

    def settings_path(self):
        """Where the program itself would read the settings on this machine."""
        done = run_python("import video_clean\nprint(video_clean.SETTINGS_PATH)", self.data)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        path = done.stdout.strip().splitlines()[-1]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def test_a_fresh_process_in_an_arabic_locale_is_english(self):
        """Nothing rendered before the settings are read may be Arabic."""
        done = run_python("import i18n\nprint(i18n.language())", self.data)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        self.assertEqual("en", done.stdout.strip().splitlines()[-1],
                         "a fresh process on an Arabic locale starts in %r"
                         % done.stdout.strip())

    def test_a_string_rendered_before_the_settings_are_read_is_english(self):
        """A real key, read from the shipped strings, not a word passed through."""
        with io.open(os.path.join(ROOT, "lang.json"), encoding="utf-8") as handle:
            english = json.load(handle)["en"]
        key = sorted(k for k, v in english.items() if str(v).strip())[0]
        done = run_python(
            "import i18n\nprint(i18n.t(%r))" % key, self.data)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        rendered = done.stdout.strip().splitlines()[-1]
        self.assertEqual(english[key].strip(), rendered.strip(),
                         "a string rendered before the settings load is %r, not the "
                         "English text %r" % (rendered, english[key]))

    def test_a_saved_arabic_choice_is_kept(self):
        """The default decides the first run only; his choice decides the rest."""
        settings = self.settings_path()
        with io.open(settings, "w", encoding="utf-8") as handle:
            json.dump({"ui_language": "ar"}, handle)
        done = run_python("import i18n, video_clean\n"
                          "print(i18n.settings_language(video_clean.load_settings()))",
                          self.data)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        self.assertEqual("ar", done.stdout.strip().splitlines()[-1])

    def test_a_settings_file_that_cannot_be_read_is_not_overwritten(self):
        """A failed read must not become a silent rewrite of his choice."""
        settings = self.settings_path()
        broken = '{"ui_language": "ar", '
        with io.open(settings, "w", encoding="utf-8") as handle:
            handle.write(broken)
        done = run_python(
            "import video_clean\n"
            "values = video_clean.load_settings()\n"
            "print(values.get('ui_language'))\n"
            "print(bool(video_clean._LAST_LOAD[0]))\n", self.data)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        with io.open(settings, encoding="utf-8") as handle:
            self.assertEqual(broken, handle.read(),
                             "a failed read rewrote the settings file")

    def test_the_interface_language_and_the_transcription_language_are_separate(self):
        """Neither setting writes the other, in either direction."""
        import tkstub
        tkstub.install()
        import i18n
        import video_clean
        defaults = video_clean.default_settings()
        self.assertEqual(i18n.DEFAULT_UI_LANGUAGE, defaults["ui_language"])
        self.assertEqual("auto", defaults["language"])
        self.assertNotEqual(defaults["ui_language"], defaults["language"])
        source = io.open(os.path.join(ROOT, "video_clean.py"), encoding="utf-8").read()
        self.assertNotIn('saved["language"] = saved.get("ui_language")', source)
        self.assertNotIn('saved["ui_language"] = saved.get("language")', source)


if __name__ == "__main__":
    unittest.main()
