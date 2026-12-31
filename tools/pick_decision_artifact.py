#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""أنهي artifact فيه قرار الـhead ده؟

البوابة بتحفظ `verdict-decision.json` باسم `verdict-decision-<head>-<run>-<attempt>`،
واللي بيهم اللي بيقرا هو الـhead: رقم التشغيل والمحاولة بيتغيروا مع كل إعادة.
بيطبع الـid، أو سطر فاضي لما مفيش - والفراغ ده هو الجواب اللي اللي بينادي عليه
بيوقف عنده، مش حاجة يخمّنها.
"""
import argparse
import json
import sys


def pick(listing, head):
    """الـartifact الأحدث لـhead ده، أو None."""
    prefix = "verdict-decision-%s-" % head
    candidates = [item for item in (listing or ())
                  if str(item.get("name") or "").startswith(prefix)
                  and not item.get("expired")]
    if not candidates:
        return None
    return max(candidates, key=lambda item: (str(item.get("created_at") or ""),
                                             item.get("id") or 0))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--head", required=True)
    parser.add_argument("--artifacts", required=True)
    args = parser.parse_args(argv)
    try:
        with open(args.artifacts, encoding="utf-8") as handle:
            listing = json.load(handle).get("artifacts") or []
    except (OSError, ValueError):
        print("")
        return 0
    found = pick(listing, args.head)
    print(found["id"] if found else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
