# Decisions taken without waiting

Two points in the brief reserved a decision for him. The checkpoint rule changed, so
each is made here, numbered, with the alternative rejected and how to reverse it.
Both are one-line reversible.

## Decision 1 (Task 3): what to do with questions whose answer is not stable

A question is **unstable** when running the same gold pipeline twice on the same
untouched database gives different answers. The causes are ties under `$sort` with a
`$limit`, `$first`/`$last` with no ordering, and `$push`/`$addToSet` order. Such a
question cannot measure a model, because a correct query can score wrong.

**Chosen:** keep the task, mark it `unstable: true`, and report every accuracy figure
twice - once over the stable set (the headline) and once over all tasks (for
continuity with the numbers already published). Never drop a task silently; the list
of unstable tasks ships with the results.

**Rejected:** excluding unstable tasks from the benchmark. It is cleaner to report,
but it hides how many questions DocSpider contains whose gold answer depends on
storage order, which is itself a finding about the dataset.

**Reverse it in one line:** filter the scored set on `unstable == false` instead of
reporting both.

## Decision 2 (Task 5): what a question means when the drift removed the field

`remove` deletes a field, so the pre-drift answer is not obtainable from the drifted
collection. Three readings were available: exclude the question, treat it as
unanswerable, or answer it against the drifted data.

**Chosen:** the question keeps its meaning and its gold answer is the answer the
drifted collection gives. It is still a well-posed question ("which departments have
no budget recorded" is answerable when budgets were dropped); what changes is the
answer, and that is the drift being measured. The task carries `lossy: true` and is
excluded from the rewrite-equivalence requirement, because no query can recover
values that are not there.

**Rejected:** treating a removed field as an unanswerable question and scoring a model
correct for saying so. That measures whether a model notices a missing field, which is
a different benchmark, and it would need a gold "unanswerable" label DocSpider does not
ship.

**Reverse it in one line:** filter the scored set on `lossy == false`.

## Decision 3 (Task 6): dev-task count is 614, not 569

The earlier figure of 569 scoreable dev tasks came from the old gold pass, which
capped execution at 10 s on a 1-vCPU machine and reported 45 dev tasks as errors
(all `timeout`). Re-running those gold pipelines with a 60 s first-attempt budget
on this machine shows all 45 complete in 1-52 ms (`task_delta_audit.json`,
`newly_executable_tasks`). The frozen gold pass (`gold_answers_frozen.json`)
confirms **0 dev errors**. Therefore all 614 dev tasks are scoreable and are used
as the denominator for model evaluation.

**Chosen:** use all 614 dev tasks; record the change from 569 → 614 with the
reason (old 45 errors were environment timeouts, not gold-query defects).

**Reverse it in one line:** filter the scored set on the 569-task subset if the
old convention is required.
