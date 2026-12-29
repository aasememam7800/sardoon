#!/bin/sh
# الدفع مستحيل من غير الفحص. الترتيب هنا هو الميكانيزم، مش تذكير:
# الفحص بياخد أساسه sha كامل، ولو خرج بغير صفر مفيش دفع.
#
# والفحص بيتنفذ على الكوميت اللي بيتدفع، مش على مجلد العمل: تعديل لسه ما
# اتكومتش بيخلي الاتنين شجرتين مختلفتين، والفحص الأخضر على واحدة بيشهد للتانية.
# عشان كده بيتعمل worktree مؤقت عند نفس الكوميت، الفحص بيشتغل جوّاه، ويتشال.
#
# الـcredential مش هنا ومش هيبقى هنا: كل checkout شايل الـtoken في `.git/config`
# بتاعه، والسكربت بيدفع عبر الـremote المضبوط من غير ما يلمس التوكن.
set -e
root="$(git rev-parse --show-toplevel)"
base="${1:?usage: tools/push.sh <base-sha> <remote> <refspec>}"
remote="${2:?usage: tools/push.sh <base-sha> <remote> <refspec>}"
refspec="${3:?usage: tools/push.sh <base-sha> <remote> <refspec>}"

source_ref="${refspec%%:*}"
commit="$(git -C "$root" rev-parse --verify "$source_ref^{commit}")" || {
  echo "tools/push.sh: the refspec's source '$source_ref' is not a commit, so there is nothing to check" >&2
  exit 1
}

# المسار جنب الشجرة، مش جوّاها: `git worktree add` جوّه `.git` بيفشل لما الشجرة
# نفسها worktree (`.git` عندها ملف مش مجلد)، والمسار الجنب ما بيبانش في
# `git status` ولا في الشجرة اللي بتتبني.
work="$(dirname "$root")/prepush-check.$$"
trap 'git -C "$root" worktree remove --force "$work" >/dev/null 2>&1 || true; rm -rf "$work"' EXIT INT TERM
git -C "$root" worktree add --detach "$work" "$commit" >/dev/null

# آلة مالهاش python3 مش زي فحص رفض: الأولى معناها إن الفحص ما اشتغلش خالص،
# والتانية معناها إنه اشتغل وقال لأ. الجملة اللي بتوصل للشخص لازم تفرّق بينهم،
# وإلا «الفحص رفض» بتبقى كذبة على آلة ناقصة أداة.
if ! command -v python3 >/dev/null 2>&1; then
  echo "tools/push.sh: there is no python3 on PATH here, so the check could not run at all - the push did not happen. Install python3, or run the check by hand." >&2
  exit 1
fi
status=0
python3 "$work/tools/prepush_check.py" "$base" "$work" || status=$?
if [ "$status" -ne 0 ]; then
  echo "tools/push.sh: the check refused (exit $status), so the push did not happen" >&2
  exit 1
fi
git push "$remote" "$refspec"
