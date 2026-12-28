# The gate reads CI itself

The readiness record used to be a second signature asserting that the checks on a
head had passed. The gate can read that fact itself, on the exact commit it is
about to merge, so the assertion is gone: a head now carries one record from the
author's side and one from the external reviewer, and the checks are observed
rather than declared.

This file is the rule the gate implements. It is written as a rule, not as an
implementation note, because the way this can silently go wrong is a stale green
counted for a head that never ran it.

## What the gate reads

- The required check names are listed explicitly, in `tools/verdict_gate.py`
  (`required_contexts`), and the list is the one the ruleset requires. A name
  that is not on the list is not evidence and is never counted.
- For each required name, the gate asks the API for the check runs on the
  **exact head commit** being merged: `commits/<head>/check-runs`. It never asks
  for the branch, the pull request, or a base commit, because those answers can
  describe a different tree.
- Within that answer it takes the **newest run per name**, ordered by the
  server's own completion time and then by run id. The API returns every attempt,
  including ones a re-run superseded, so "the last row in the array" is not the
  newest run; the array order is not the time order.
- A green run of the same name on a different commit is never accepted. It
  cannot be reached by this query, and no fallback to a base or a previous head
  exists.

## What counts as green

| conclusion | counted as |
| --- | --- |
| `success` | green |
| `neutral` | green: the check ran and had nothing to block |
| `skipped` | **not green** for a required name |
| `failure`, `cancelled`, `timed_out`, `action_required`, `stale` | not green |
| no run at all on this head | not green |

`skipped` is refused for a required check because a skipped required check is a
check that did not run, and a required check that did not run is the shape of a
head that was never tested. Where a workflow skips a step by design, that step
is not a required check name. This is deliberately stricter than the old
`head_checks` reading, which treated `skipped` as harmless because the old
workflow left reserved rows on `main`'s commits.

A check that is still `queued` or `in_progress` is not green either: the decision
refuses to pass while anything on the head is running, and says which names.

## What a refusal says

A refusal names every required check that is not green, with its conclusion, or
with "no run on this head" when there is none. A refusal that says only "checks
failed" sends the reader to the API to find out what failed, which is the same
work the gate was supposed to do.

## What this does not do

It does not say the checks are the right checks, and it does not say a green
suite is a review. It says the suite that the ruleset requires concluded green on
the exact commit being merged, which is a fact about that commit and nothing
else.

## The two records

- **Author side**: declares its role, carries the author's signature, and is
  validated as an author-side record. It is not evidence of independence and is
  not asked to satisfy the reviewer's form.
- **Reviewer**: declares the reviewer role and is the only record that satisfies
  the independence requirement.

The gate requires one of each on the head, refuses when either is missing, and
refuses when a record's declared role does not match the check it is being used
for. That last clause is the fix for #687: the question is not "does this record
look like a reviewer record" but "is this record being used for the role it
declares, and does the declaration match the check".
