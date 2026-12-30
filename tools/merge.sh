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

# المضيف اللي الدمج بيروح له متغيّر بيئة، والإنتاج هو الافتراضي بس. الحالة اللي
# بتحكم على السكربت لازم تقدر تقول النداء رايح فين، وإلا الحالة بتعتمد على نظام
# التشغيل يوقفه - والريد يوم 30 ديسمبر كان اختبار وصل لـendpoint الدمج الحقيقي.
api_base="${MERGE_API_BASE:-${GITHUB_API_URL:-https://api.github.com}}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "tools/merge.sh: there is no python3 on PATH here, so the recheck could not run at all - the merge did not happen." >&2
  exit 1
fi

status=0
recheck_output=$(GITHUB_API_URL="$api_base" python3 "$(dirname "$0")/verdict_gate.py" \
  --recheck "$pr" --base "$base" --repo "$GITHUB_REPOSITORY") || status=$?
printf '%s\n' "$recheck_output"
if [ "$status" -ne 0 ]; then
  echo "tools/merge.sh: the recheck refused (exit $status), so the merge did not happen" >&2
  exit 1
fi
head=$(printf '%s\n' "$recheck_output" | sed -n 's/^head_sha=//p' | tail -1)
if [ -z "$head" ]; then
  echo "tools/merge.sh: the recheck did not say which head it checked, so nothing is merged" >&2
  exit 1
fi

# الـsha في النداء بيقفل النافذة اللي بين الفحص والدمج: GitHub بيرفض الدمج لو
# الـhead اتحرك، بدل ما يدمج head تاني ما اتفحصش.
payload=$(printf '{"merge_method":"merge", "sha": "%s"}' "$head")
# الخروج بصفر هنا معناه حاجة واحدة بس: الدمج حصل. `-f` بيخلي curl يخرج بغير صفر
# على أي HTTP error، والرد نفسه بيتقرا كمان - 200 بيقول merged false هو دمج ما
# حصلش، ولو عدّى بصفر يبقى السكربت بيقول دمج وهو ما دمجش.
status=0
response=$(curl -sS -f -X PUT \
  -H "Authorization: token $GITHUB_TOKEN" \
  -H "Accept: application/vnd.github+json" \
  -d "$payload" \
  "$api_base/repos/$GITHUB_REPOSITORY/pulls/$pr/merge") || status=$?
if [ "$status" -ne 0 ]; then
  echo "tools/merge.sh: GitHub refused the merge (curl exit $status), so the merge did not happen" >&2
  exit 1
fi
case "$response" in
  *'"merged": true'*|*'"merged":true'*) ;;
  *)
    echo "tools/merge.sh: the response did not say the pull request merged, so the merge did not happen" >&2
    exit 1
    ;;
esac
echo "tools/merge.sh: merged pull request $pr"
