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
python3 "$work/tools/prepush_check.py" "$base" "$work" || {
  echo "tools/push.sh: the check refused, so the push did not happen" >&2
  exit 1
}
git push "$remote" "$refspec"
