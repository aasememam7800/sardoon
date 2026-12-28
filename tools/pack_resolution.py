#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The demucs pack's pinned download resolution, and the check that it has not rotted.

`musicpack.DOWNLOAD_MB` is a number the interface shows a person before they
start a download. It is only a measurement if the repository can point at the
files it was measured from, so those files are pinned here: every wheel the
target resolves to, with its version, its byte size and its sha256, and the
model file the pack fetches.

The split is deliberate. `--refresh` is the only mode that touches the network;
it resolves the roots for the target and rewrites the pin. The test that holds
`DOWNLOAD_MB` reads the pin and does arithmetic, so a required check never
depends on PyPI being up. `--check` resolves live and compares, so the pin
cannot rot silently - that one is allowed to be the slow, flaky one, and it runs
on a schedule rather than on every pull request.

Usage:
    python3 tools/pack_resolution.py --refresh   # rewrite the pin (network)
    python3 tools/pack_resolution.py --check     # compare pin with live (network)
    python3 tools/pack_resolution.py --total     # sum the pin (offline)
    python3 tools/pack_resolution.py --measure-unpacked   # what the wheels weigh on
                                                          # disk (network: it downloads
                                                          # every wheel and reads its index)
"""
import io
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIN = os.path.join(ROOT, "tools", "pack_resolution.json")
ROOTS = [("torch", "2.14.1"), ("demucs", "4.1.0")]
TARGET = {"platform": "win_amd64", "python": "3.12", "system": "win32"}
MODEL = {
    "name": "htdemucs",
    "filename": "955717e8-8726e21a.th",
    "bytes": 84141911,
    "url": ("https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/"
            "955717e8-8726e21a.th"),
}
# A requirement whose marker names another platform is not part of this target.
# A requirement whose marker names another platform, another interpreter or
# another runtime is not part of this target. Kept as one place so a marker
# nobody thought about shows up as a wheel in the pin rather than as a number
# that quietly drifts.
OTHER_PLATFORM = re.compile(
    r'platform_system\s*==\s*"(Linux|darwin)"|platform_system\s*!=\s*"win32"'
    r'|sys_platform\s*==\s*"(darwin|emscripten)"'
    r'|python_version\s*<\s*"3\.(?:[0-9]|1[01])"')
EXTRA = re.compile(r'extra\s*==')


def _get(url):
    with urllib.request.urlopen(url, timeout=30) as handle:
        return json.load(handle)


def _meta(name, version):
    return _get("https://pypi.org/pypi/%s/%s/json" % (name, version))


def _latest(name):
    return _get("https://pypi.org/pypi/%s/json" % name)["info"]["version"]


def _wanted(requirement):
    """Is this requirement part of the target, and what is its name?"""
    if EXTRA.search(requirement):
        return None
    head, _, marker = requirement.partition(";")
    if marker and OTHER_PLATFORM.search(marker):
        return None
    name = re.match(r"\s*([A-Za-z0-9_.\-]+)", head)
    return name.group(1) if name else None


def _wheel(name, version):
    """The wheel pip would take for the target, or None."""
    files = [f for f in _meta(name, version)["urls"]
             if f["filename"].endswith(".whl")]
    pure = None
    for f in files:
        filename = f["filename"]
        if "win_amd64" in filename and ("cp312" in filename or "abi3" in filename):
            return f
        if pure is None and "-none-any.whl" in filename:
            pure = f
    return pure


def resolve():
    """Every wheel the roots resolve to for the target, pinned by version."""
    pinned = dict((name.lower(), version) for name, version in ROOTS)
    queue = list(ROOTS)
    seen = {}
    while queue:
        name, version = queue.pop(0)
        key = name.lower().replace("_", "-")
        if key in seen:
            continue
        seen[key] = (name, version)
        for requirement in (_meta(name, version)["info"].get("requires_dist") or []):
            dependency = _wanted(requirement)
            if not dependency:
                continue
            dependency_key = dependency.lower().replace("_", "-")
            if dependency_key in seen:
                continue
            queue.append((dependency, pinned.get(dependency_key) or _latest(dependency)))
    wheels = []
    for key in sorted(seen):
        name, version = seen[key]
        found = _wheel(name, version)
        if found is None:
            raise SystemExit("no wheel for %s==%s on %s" % (name, version, TARGET))
        wheels.append({
            "name": name,
            "version": version,
            "filename": found["filename"],
            "bytes": found["size"],
            "sha256": (found.get("digests") or {}).get("sha256", ""),
        })
    return {
        "schema": "subflow.pack-resolution/v1",
        "target": TARGET,
        "roots": ["%s==%s" % pair for pair in ROOTS],
        "note": ("Generated by tools/pack_resolution.py --refresh. Every wheel the "
                 "roots resolve to for the target, with the size and hash PyPI "
                 "publishes for the file pip would take. The model is not a wheel: "
                 "its byte count is the content-length its host returns."),
        "wheels": wheels,
        "model": MODEL,
    }


def total_bytes(pin):
    return sum(entry["bytes"] for entry in pin["wheels"]) + pin["model"]["bytes"]


def wheel_url(entry):
    """The file pip would take for this wheel, as PyPI publishes it."""
    for found in _meta(entry["name"], entry["version"])["urls"]:
        if found["filename"] == entry["filename"]:
            return found["url"]
    return None


def unpacked_size(url, folder):
    """البايتات اللي الويل بيكتبها على القرص: مجموع مقاسات الفهرس اللي جواه.

    ده الرقم اللي بيحدد المساحة المطلوبة، ومش ممكن يتقري من PyPI: الميتاداتا
    بتقول حجم الملف المضغوط بس. عشان كده القياس بينزّل الويل ويفتح الفهرس.
    """
    path = os.path.join(folder, os.path.basename(url))
    if not os.path.exists(path):
        urllib.request.urlretrieve(url, path)
    with zipfile.ZipFile(path) as archive:
        return sum(item.file_size for item in archive.infolist())


def _walk_bytes(root):
    """(الملفات، المجلدات، st_size، المحجوز) لشجرة مفكوكة."""
    files = dirs = logical = allocated = 0
    for folder, names, filenames in os.walk(root):
        dirs += 1
        allocated += os.lstat(folder).st_blocks * 512
        for name in filenames:
            path = os.path.join(folder, name)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            st = os.lstat(path)
            files += 1
            logical += st.st_size
            allocated += st.st_blocks * 512
    return files, dirs, logical, allocated


def measure_unpacked(pin):
    """يسجّل لكل ويل حجمه بعد فك الضغط ومكانه على القرص، والمجموع، في الپين.

    الرقم اللي المساحة بتتحسب بيه هو المحجوز (`st_blocks * 512`) مش مجموع
    أطوال الملفات: نظام الملفات بيدي كل ملف بلوك كامل، وtorch وحده 475,876,287
    بايت على آلاف الملفات - الفرق بين الرقمين مش هامش، هو مساحة مش موجودة في
    الحساب المنطقي.
    """
    folder = tempfile.mkdtemp(prefix="pack-unpacked-")
    try:
        files = dirs = logical = allocated = 0
        for entry in pin["wheels"]:
            url = wheel_url(entry)
            if not url:
                raise SystemExit("no file on PyPI matches %s" % entry["filename"])
            path = os.path.join(folder, os.path.basename(url))
            if not os.path.exists(path):
                urllib.request.urlretrieve(url, path)
            with zipfile.ZipFile(path) as archive:
                entry["unpacked_bytes"] = sum(i.file_size for i in archive.infolist())
                target = os.path.join(folder, entry["filename"] + ".d")
                archive.extractall(target)
            one_files, one_dirs, one_logical, one_allocated = _walk_bytes(target)
            entry["allocated_bytes"] = one_allocated
            files += one_files
            dirs += one_dirs
            logical += one_logical
            allocated += one_allocated
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    pin["unpacked"] = {
        "block_size": os.statvfs(tempfile.gettempdir()).f_frsize,
        "files": files,
        "dirs": dirs,
        "logical_bytes": logical,
        "allocated_bytes": allocated,
        "rounding_bytes": allocated - logical,
        "note": ("Measured by tools/pack_resolution.py --measure-unpacked: every wheel "
                 "is extracted and walked, and the allocated total is the sum of "
                 "st_blocks * 512 over files and directories on a filesystem whose "
                 "block size is recorded here. The logical total is the same tree's "
                 "st_size, and rounding_bytes is the difference - the space block "
                 "rounding takes. The model is not expanded, so it is not counted "
                 "here; its bytes are already in the download total."),
    }
    return pin


def carried_unpacked(pin, live):
    """`--refresh` بيسيب قياس فك الضغط لو الملف نفسه ما اتغيّرش.

    القياس بيتطلب تنزيل كل ويل، فمش بيتعمل مع كل refresh؛ الويل الجديد بيوصل
    من غير `unpacked_bytes`، والتست بيفشل عليه بدل ما الرقم يبقى قديم في صمت.
    """
    known = dict((entry["filename"], entry.get("unpacked_bytes"))
                 for entry in pin.get("wheels") or [])
    for entry in live["wheels"]:
        if known.get(entry["filename"]):
            entry["unpacked_bytes"] = known[entry["filename"]]
    if pin.get("unpacked"):
        live["unpacked"] = pin["unpacked"]
    return live


def load():
    with io.open(PIN, encoding="utf-8") as handle:
        return json.load(handle)


def write(pin):
    with io.open(PIN, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(pin, handle, indent=2, sort_keys=False, ensure_ascii=False)
        handle.write("\n")


def compare(pin, live):
    """Every difference between the pinned resolution and a live one."""
    mine = dict((entry["filename"], entry) for entry in pin["wheels"])
    theirs = dict((entry["filename"], entry) for entry in live["wheels"])
    problems = []
    for filename in sorted(set(theirs) - set(mine)):
        problems.append("the pin is missing %s (%d bytes)"
                        % (filename, theirs[filename]["bytes"]))
    for filename in sorted(set(mine) - set(theirs)):
        problems.append("the pin lists %s, which the tree no longer resolves to"
                        % filename)
    # اللي `--refresh` بيجيبه من PyPI بس: الاسم والنسخة والحجم والهاش. القياس
    # اللي بيتاخد من الملف نفسه (`unpacked_bytes`) مش في الرد اللايف، فمقارنته
    # كانت هتقول إن كل ويل اتغيّر بعد كل refresh.
    fields = ("name", "version", "filename", "bytes", "sha256")
    for filename in sorted(set(mine) & set(theirs)):
        pinned = dict((key, mine[filename].get(key)) for key in fields)
        live_one = dict((key, theirs[filename].get(key)) for key in fields)
        if pinned != live_one:
            problems.append("%s: pinned %s, live %s" % (filename, pinned, live_one))
    if total_bytes(live) != total_bytes(pin):
        problems.append("the pin sums to %d bytes and the live resolution to %d"
                        % (total_bytes(pin), total_bytes(live)))
    return problems


def main(argv):
    if "--refresh" in argv:
        pin = carried_unpacked(load(), resolve())
        write(pin)
        print("wrote %s: %d wheels + the model, %d bytes = %.2f MB"
              % (PIN, len(pin["wheels"]), total_bytes(pin),
                 total_bytes(pin) / 1000000.0))
        return 0
    if "--measure-unpacked" in argv:
        pin = measure_unpacked(load())
        write(pin)
        block = pin["unpacked"]
        print("wrote %s: %d file(s) in %d dir(s) on %d-byte blocks take %d bytes "
              "allocated = %.2f MB (%d logical, %d of rounding)"
              % (PIN, block["files"], block["dirs"], block["block_size"],
                 block["allocated_bytes"], block["allocated_bytes"] / 1000000.0,
                 block["logical_bytes"], block["rounding_bytes"]))
        return 0
    pin = load()
    if "--total" in argv:
        print("%d" % total_bytes(pin))
        return 0
    if "--check" in argv:
        problems = compare(pin, resolve())
        if not problems:
            print("the pin matches the live resolution: %d wheels, %d bytes"
                  % (len(pin["wheels"]), total_bytes(pin)))
            return 0
        for problem in problems:
            print("::error::%s" % problem)
        return 1
    if "--self-test" in argv:
        # The check has to be able to fail: drop one wheel and add one byte, and
        # both differences must be named.
        live = load()
        broken = json.loads(json.dumps(live))
        broken["wheels"] = broken["wheels"][1:]
        broken["wheels"][0]["bytes"] += 1
        problems = compare(live, broken)
        if len(problems) < 2:
            print("::error::the comparison saw %d problem(s) in a pin with a "
                  "missing wheel and a moved size: %s"
                  % (len(problems), problems))
            return 1
        if compare(live, live):
            print("::error::the comparison disagrees with an identical pin")
            return 1
        print("the check can fail: %d problem(s) named for a pin with a missing "
              "wheel and a moved size" % len(problems))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
