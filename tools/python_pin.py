#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""الـinterpreter متثبّت لكل منصة على أحدث patch عندها، مش على رقم واحد للكل.

`python-version: '3.11'` عيلة مش إصدار. وتثبيت رقم واحد في كل الـworkflows غلط
بشكل تاني: `actions/python-versions` مش بتبني كل patch لكل منصة - 3.11.18 موجود
لـ linux و rhel بس، و3.11.9 هو أحدث 3.11 على win32 و darwin. فتثبيت 3.11.18 في
شغل ويندوز بيفشل على كل job ويندوز بـ "The version ... was not found for Windows".
اتشاف ده على runners حمرا، وكان المفروض يتشاف في الشجرة.

القاعدة هنا: كل job بيتثبّت على **أحدث patch متاح للمنصة اللي بيشتغل عليها**،
والتثبيت بيتقارن بقايمة المنصة دي نفسها. يعني:
- منصة مش موجودة في القايمة = فشل (مفيش بناء ليها خالص).
- الـpatch المثبّت مالوش ملف للمنصة = فشل.
- فيه patch أحدث لنفس المنصة = فشل، لأن التثبيت بيقادم.
- قايمة ما اتقرتش = فشل، مش نجاح: تثبيت محدش عارف هو ورا ولا لأ هو تثبيت متقادم.
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
MANIFEST_URL = "https://raw.githubusercontent.com/actions/python-versions/main/versions-manifest.json"
FULL = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$")
# قاعدة بالبادئة، مش خريطة أسماء: خريطة من تسع تسميات بتتقادم أول ما job
# يغيّر الـimage، والبادئة بتسيب الفشل الصريح في مكانه المفيد - تسمية مش
# معروفة بتفشل، بدل ما تتضاف للخريطة وتنسى.
RUNNER_PREFIXES = (("windows-", "win32"), ("ubuntu-", "linux"),
                   ("linux-", "linux"), ("macos-", "darwin"))
DEFAULT_ARCH = "x64"


def platform_for(runner):
    label = str(runner or "").strip().lower()
    for prefix, platform in RUNNER_PREFIXES:
        if label.startswith(prefix):
            return platform
    return ""


def arch_for(runner):
    """arm64 لو الليبل بيقول arm، وإلا x64: نفس قاعدة البادئة، مش جدول تسميات."""
    return "arm64" if "arm" in str(runner or "").strip().lower() else DEFAULT_ARCH


def pins(folder=None):
    """(الملف، الـjob، الـrunner، الإصدار) لكل python-version في الـworkflows."""
    folder = Path(folder or WORKFLOWS)
    found = []
    for path in sorted(list(folder.glob("*.yml")) + list(folder.glob("*.yaml"))):
        job, runner = "", ""
        for line in path.read_text(encoding="utf-8").splitlines():
            # الكومنت بيتشال قبل أي مفتاح، مش بعده: `# runs-on: ubuntu-latest`
            # فوق `runs-on: windows-latest` الحقيقي كان بيخلي job ويندوز يتقاس
            # لينكس، والتثبيت يعدّي على إصدار ويندوز ما عندوش بناء ليه. الترتيب
            # هو العيب، مش القراءة.
            if line.strip().startswith("#"):
                continue
            match = JOB.match(line)
            if match:
                job, runner = match.group(1), ""
                continue
            if "runs-on:" in line:
                runner = line.split("runs-on:", 1)[1].strip().split()[0] if line.split("runs-on:", 1)[1].strip() else ""
                continue
            if "python-version:" in line:
                value = line.split("python-version:", 1)[1].strip().strip("'\"")
                found.append((path.name, job, runner, value))
    return found


def manifest_table(manifest):
    """{(platform, arch, version)} من ملف actions/python-versions.

    المعمارية جزء من المفتاح: بناء win32/arm64 مش بيغطي تثبيت على x64، وده نفس
    الفشل اللي بدأ الصف ده، بفرق حقل واحد - والحقل موجود في الملف أصلًا.
    """
    table = set()
    for row in manifest if isinstance(manifest, list) else []:
        version = str(row.get("version") or "")
        if not FULL.match(version):
            continue
        for item in row.get("files") or []:
            platform = str(item.get("platform") or "")
            arch = str(item.get("arch") or "")
            if platform and arch:
                table.add((platform, arch, version))
    return table


def newest_for(platform, table, minor, arch=DEFAULT_ARCH):
    """أحدث patch لنفس الـminor على (المنصة، المعمارية) دي.

    `arch=None` معناها أي معمارية: الفرق بين «المنصة ما عندهاش الـminor ده»
    و«عنده بس ببناء معمارية تانية» فرق في التشخيص، والاتنين كانوا بيرجّعوا نفس
    الجملة قبل كده.
    """
    versions = [version for plat, file_arch, version in table
                if plat == platform and (arch is None or file_arch == arch)
                and version.startswith(minor + ".")]
    if not versions:
        return ""
    return max(versions, key=lambda v: tuple(int(part) for part in v.split(".")))


def problems(entries, table):
    """كل سبب يخلي التثبيت غلط، مكتوب بجملته."""
    found = []
    for name, job, runner, value in entries:
        where = "%s (%s)" % (name, job or "?")
        if not FULL.match(value):
            found.append("%s asks for %r, which is not a full major.minor.patch" % (where, value))
            continue
        platform = platform_for(runner)
        if not platform:
            found.append("%s runs on %r, which is not mapped to a platform, so its pin "
                         "cannot be checked" % (where, runner or "?"))
            continue
        minor = ".".join(value.split(".")[:2])
        if not newest_for(platform, table, minor, arch=None):
            found.append("%s runs on %s, which has no python build in the manifest at all"
                         % (where, platform))
            continue
        arch = arch_for(runner)
        if (platform, arch, value) not in table:
            found.append("%s pins %s, and the manifest has no %s %s build of that patch - "
                         "the newest %s %s patch there is %s"
                         % (where, value, platform, arch, platform, arch,
                            newest_for(platform, table, minor, arch)))
            continue
        # الـpatch المثبّت نفسه موجود للـarch، فأكيد فيه patch في نفس الـminor -
        # والـ`or value` بيمنع انهيار لو القايمة اتغيّرت تحت الفحص.
        newest = newest_for(platform, table, minor, arch) or value
        if tuple(int(p) for p in value.split(".")) < tuple(int(p) for p in newest.split(".")):
            found.append("%s pins %s while %s has %s, so the pin is ageing"
                         % (where, value, platform, newest))
    return found


def read_manifest(fetch=None):
    """القايمة، أو (None، السبب) لما ما تتقراش."""
    try:
        if fetch is None:
            request = urllib.request.Request(MANIFEST_URL,
                                             headers={"User-Agent": "subflow-pin-check"})
            with urllib.request.urlopen(request, timeout=30) as answer:
                return json.loads(answer.read().decode("utf-8")), ""
        return fetch(), ""
    except Exception as error:
        return None, "the versions manifest could not be read: %s" % (error,)


def check(fetch=None, folder=None):
    """(رمز الخروج، السطور اللي تتطبع)."""
    entries = pins(folder)
    if not entries:
        return 1, ["no workflow asks for a Python version, so there is no pin to check"]
    manifest, why = read_manifest(fetch)
    if manifest is None:
        return 1, ["%s - the pin's age is unknown, and an unmeasured pin is not a current one"
                   % why]
    found = problems(entries, manifest_table(manifest))
    if found:
        return 1, found
    lines = ["%d pin(s) checked, every one the newest patch its platform has:" % len(entries)]
    for name, job, runner, value in entries:
        platform = platform_for(runner)
        minor = ".".join(value.split(".")[:2])
        lines.append("  %s (%s) on %s: newest %s"
                     % (name, job or "?", platform,
                        newest_for(platform, manifest_table(manifest), minor)))
    return 0, lines


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", help="read the versions manifest from a file instead of the network")
    args = parser.parse_args(argv)
    fetch = None
    if args.manifest:
        fetch = lambda: json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    code, lines = check(fetch=fetch)
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
