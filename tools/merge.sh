#!/bin/sh
# الدمج مش من غير الفحص. الترتيب هنا هو الميكانيزم، مش تذكير:
# البوابة بتقرا الريكوردات على الهيد في اللحظة دي، ولو خرجت بغير صفر مفيش دمج.
#
# السبب إن ده سكربت مش عادة: القرار بيتكتب في ملف مالوش تاريخ انتهاء، وريكورد
# بيتنشر بعد القرار بيوصل للصفحة وما بيوصلش للدمج - اتقاس على c9eae7c2، وعلى
# #756 و#773، وكل مرة كان الحد اللي بيمسكها حد فاكر.
set -e
pr="${1:?usage: tools/merge.sh <pull-request> <expected-base-sha>}"
base="${2:?usage: tools/merge.sh <pull-request> <expected-base-sha>}"
: "${GITHUB_TOKEN:?tools/merge.sh needs GITHUB_TOKEN in the environment}"
: "${GITHUB_REPOSITORY:?tools/merge.sh needs GITHUB_REPOSITORY in the environment}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "tools/merge.sh: there is no python3 on PATH here, so the recheck could not run at all - the merge did not happen." >&2
  exit 1
fi

status=0
python3 "$(dirname "$0")/verdict_gate.py" --recheck "$pr" --base "$base" || status=$?
if [ "$status" -ne 0 ]; then
  echo "tools/merge.sh: the recheck refused (exit $status), so the merge did not happen" >&2
  exit 1
fi

payload=$(printf '{"merge_method":"merge"}')
curl -sS -X PUT \
  -H "Authorization: token $GITHUB_TOKEN" \
  -H "Accept: application/vnd.github+json" \
  -d "$payload" \
  "https://api.github.com/repos/$GITHUB_REPOSITORY/pulls/$pr/merge"
