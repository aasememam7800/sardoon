# Branches that stay

A branch on this list is here because it holds evidence for a defect that is still open and
that nothing else holds in the same form. It is not a judgement about the branch's quality and it does not
make the branch permanent: each entry says what it holds and what ends it. A branch deleted
while its defect is open turns a defect into a rumour, which is why this list exists.

**Nothing reads this file yet, and nothing enforces it.** There is no guard for branch preservation
today - not a script, not a check, not a workflow - so this file is a reason for a person rather than a rule a
machine follows. It becomes more than that only when the pruning pass itself reads it, and no such pass exists in
the tree. The pruning row in `QUEUE.md` is written to name this file as the first thing that pass reads; that row
is not in the tree yet, and until it lands the only protection a branch here has is whoever happens to read this
page. The row is cited as a rule rather than by number on purpose: three rows were renumbered on 31 December, and
a number here would drift the moment the queue is edited again.

Everything not on this list may be deleted once its pull request is closed and its work has
landed or been abandoned.

## `recut/burn-text` - head `c0f40e7642ed58be82e3e854fbb64b3ac6023161`

**What it holds.** The version of the Arabic burn that failed. #171 reported the line that splits «نتأكد»
mid-word on the Windows display, the pull request was closed unmerged on 23 December 2026, and this head is the
one it was closed at.

**The code and the case are both on `main`, in later versions - this branch is the record of the failure, not the
only copy of the code.** `subflow_qt/burn_text.py` arrived on `main` in `e3061638`, and `tests/test_qt_burn_text.py`
is there too. Both have moved since: against this head, `burn_text.py` is +76/-25 and the test file is +50/-104.
So what exists only here is the pair as it stood when the run failed, and a case reconstructed from a description,
or taken from a version that has since been rewritten, is a different case.

**Measured on 31 December, so this is no longer a guess either way.** The case was put in front of the real
Windows display: dispatched run `52991529106`, a throwaway branch off `09376ec0` that added
`tests/test_qt_burn_text.py` to that job's file list and printed `git rev-parse HEAD` before the tests. Nine cases
ran; eight passed; one failed - `test_a_mixed_line_is_drawn_where_qt_lays_it_out`, at `tests/test_qt_burn_text.py:115`,
with "78% of the line's pixels are not where Qt puts them: the words are printed over each other". The wrap cases
that use the sentence containing «نتأكد» passed, so **`main` reproduces a display defect in a mixed Arabic, Latin
and digit line, and does not reproduce the mid-word split**. Those are two different failures, and this entry is
about the second.

**What ends it.** Someone shows that `main`'s case reproduces the split, or the defect is settled with the failing
pair recorded somewhere permanent. Shipping a build does not end it: a case that is the record of a failure does
not stop being that when a build goes out.

**Checkable.** `git cat-file -e c0f40e76:tests/test_qt_burn_text.py` for the case, `git log --oneline --diff-filter=A
main -- subflow_qt/burn_text.py` for when the code reached `main`, and `git diff c0f40e76:subflow_qt/burn_text.py
main:subflow_qt/burn_text.py` for how far it has moved.

**Not the same branch as these five.** `trial/burn-text-is-text`, `fix/the-burn-is-one-implementation`,
`queue/row-e2e-arabic-burn`, `trial/e2e-arabic-burn` and `fix/e2e-arabic-burn` all carry
`subflow_qt/burn_text.py` as well, and each is a different head on a different pull request.
None of them is #171's, and none of them is the pair that failed.
