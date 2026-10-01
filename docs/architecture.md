# notesmith architecture note

## Shape

One root agent, `NotesmithOrchestrator`, written as a plain Python `BaseAgent`. It decides the control flow in code and calls sub-agents by name. Models only do language work inside the sub-agents.

```
Intake -> (ask and stop) or -> [Research] -> Strategist -> Writers(Copy || Meta)
       -> Assembler -> ReviewLoop(Critic + tools, Reviser) x3 -> Finalizer
later turns: RevisionReviser -> ReviewLoop -> Finalizer
```

## Shared state

Agents never pass text to each other directly. Each writes one `output_key` in session state and later agents read it through `{key}` templates: `intake`, `brief`, `pillars`, `copy_draft`, `meta_draft`, `note`, `critique`, `final_note`. The original material (`source_text`) is kept separately, so no step depends on chat history. Sub-agents set `include_contents="none"` to control token growth.

## What code decides, what the model decides

| Code | Model |
|---|---|
| Ask or proceed (required fields, optional asked once) | Reading material into fields |
| Search or not (only if the user asked) | Angle, wording, tone |
| New note or revision turn | Reviewing tone, repetition, unsupported claims |
| Title and length limits, invented numbers, names, time words | |
| Whether the review loop may exit | |

`exit_loop` re-runs the code checks on the current note and only ends the loop if they pass, so the critic cannot approve a failing note. The Finalizer runs the checks once more, so the final message never depends on what a model said.

## Failure and honesty

If three rounds do not fix a hard-rule problem, the note is delivered with the exact remaining issues ("title is 3 characters over") and the option to run another round. Facts from a web search are marked "verify before publishing". Fields the user left vague must stay vague: no specific numbers.

## Trade-offs

- Custom orchestration is more code than `SequentialAgent`, but ask-or-proceed and loop exit are testable without a model (86 offline tests with a scripted model).
- Rules live in `config/` with their source and status, so a wrong limit is a one-line fix.
- Status labels on fields come from the model, so code cannot fully verify them. Observed once: a model reading "weekly meeting rhythm" as a timeline.
- The model reviewer approved a note with small invented details in one run. Mitigation: the reviewer now gets the original material and a checklist, and the code checks time words. Not a guarantee.

## Production gaps (what I would do before real users)

Authentication in front of the API, per-user sessions in a database instead of memory, spend caps and rate limits, retries and timeouts around model calls, structured logs, and an eval set that runs in CI against a fixed model version.
