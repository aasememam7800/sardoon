# -*- coding: utf-8 -*-
"""The one pure function the manifest builder needs, in a module with no Qt.

The tooltip of the output box is the folder the run will write to, so it is a
different path on every machine. Recording it verbatim made `--check` fail on
every second run, which is why it is stabilised at all. The stabiliser is a
string transformation and nothing about it needs a GUI, so it lives here rather
than in the builder: a reviewer without PySide6 can import this, and the case
that covers it runs anywhere.

The pattern has to recognise the shape a path takes on every platform. It was
written with its backslashes doubled, which the regex engine reads as two
literal backslashes, so the Windows alternative could never match a real Windows
path: the field was stabilised on Linux and a literal machine path on Windows,
and a manifest can only hold one. That is why the three shapes below are the
test, and why the Windows work folder is one of them.
"""
import re

# One literal backslash in a regex is `\\`; in a raw string that is two
# characters, which is what is written here on purpose.
TEMP = re.compile(
    r"(/tmp/[A-Za-z0-9_.-]+"                                              # POSIX temp
    r"|[A-Za-z]:\\Users\\[^\\]+\\AppData\\Local\\Temp\\[A-Za-z0-9_.-]+"  # Windows user temp
    r"|[A-Za-z]:\\a\\[^\\]+\\[^\\]+"                                      # the CI work folder
    r")"
)


def stable(text):
    """Replace a path the run invented with one token, on every platform.

    The separators after the token are normalised too, so the POSIX and the
    Windows shapes reduce to the same string rather than to two strings that
    differ by a slash.
    """
    out = TEMP.sub("<tmp>", str(text or ""))
    return re.sub(r"<tmp>\\", "<tmp>/", out)
