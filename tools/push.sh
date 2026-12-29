#!/bin/sh
# الدفع مستحيل من غير الفحص. الترتيب هنا هو الميكانيزم، مش تذكير:
# الفحص بياخد أساسه sha كامل، ولو خرج بغير صفر مفيش دفع.
#
# البوابة عايشة في الشجرة مع الكود اللي بتحرسه: أي رأس بيتدفع بيعدّي على النسخة
# اللي في الشجرة، فالسجل بيوصف اللي اشتغل فعلًا مش ملف بره الشجرة حد عدّله.
#
# الـcredential مش هنا ومش هيبقى هنا: كل checkout شايل الـtoken في `.git/config`
# بتاعه، والسكربت بيدفع عبر الـremote المضبوط من غير ما يلمس التوكن.
set -e
root="$(git rev-parse --show-toplevel)"
base="${1:?usage: tools/push.sh <base-sha> <remote> <refspec>}"
remote="${2:?usage: tools/push.sh <base-sha> <remote> <refspec>}"
refspec="${3:?usage: tools/push.sh <base-sha> <remote> <refspec>}"
python3 "$root/tools/prepush_check.py" "$base" "$root" || {
  echo "tools/push.sh: the check refused, so the push did not happen" >&2
  exit 1
}
git push "$remote" "$refspec"
