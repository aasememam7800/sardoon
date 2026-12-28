set -euo pipefail
# الشرط ده على الـSHA اللي بيتنشر بالظبط، مش على الهيد اللي قبله ولا على
# trial. بيتقري من الـrun اللي بننسخ منه، لأن ده اللي اتبنى فعلًا.
if [ -z "${RUN_ID:-}" ]; then
  echo "release independence: no build run id, so there is no SHA to check. Refusing to publish."
  exit 1
fi
sha="$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$RUN_ID" --jq .head_sha)"
if [ -z "$sha" ] || [ "$sha" = "null" ]; then
  echo "release independence: the build run $RUN_ID names no head SHA. Refusing to publish."
  exit 1
fi
echo "release independence: checking the SHA this build was made from: $sha"
python3 tools/release_independence.py --repo "$GITHUB_REPOSITORY" --sha "$sha"
