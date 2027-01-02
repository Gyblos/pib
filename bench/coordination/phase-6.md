# Phase VI · Native coordination calibration

## Recorded results

| Strategy | Controls passed | Mock requests | Native tool results | Median pib ms |
| --- | ---: | ---: | ---: | ---: |
| single | 4/4 | 16 | 12 | 80 |
| delegate | 4/4 | 28 | 20 | 139 |
| reviewer | 4/4 | 32 | 24 | 113 |
| swarm | 4/4 | 32 | 20 | 125 |
| collaborative | 4/4 | 36 | 24 | 172 |
| hierarchical | 4/4 | 44 | 32 | 156 |

Timings cover scripted pib execution only. Docker grading and fixture preparation are excluded. Differences reflect fixed scripts and machine load.

## Scope

Four historical repairs × six ways to organize the work. This is a positive control for native tool use, coordination and grading. A local scripted model supplies a known upstream edit and predetermined messages. No architecture has to discover a fix. Never combine these rows with real inference results.

The runner builds pib from a Git archive of `412891de3cfee2b8651c9e7094cdfa43e1b3d6d6` with Blood 0.0.28. Each trial has its own temporary session directory and a fresh copy of the pinned src and tests trees. Within a trial the root and children share that copy. There is one writer. The local commands are fixed syntax checks. Never substitute unscripted responses in this local runner.

## Fixture controls

The fixture definitions pin the repository, broken base, accepted fix and test module. Before the matrix runs, each base must pass the original module, fail the updated module, and pass the updated module after the known fix. Counts from the calibration run follow.

| Task | Repository | Original passing | Updated failing on base | Updated passing after fix |
| --- | --- | ---: | ---: | ---: |
| env · environment help and hints | pallets/click | 664 | 9 | 676 |
| help · short descriptions | pallets/click | 14 | 6 | 36 |
| mac · macOS compatibility tags | pypa/packaging | 276 | 5 | 281 |
| eq · specifier equality | pypa/packaging | 2,111 | 1 | 2,112 |

Two equality tests were skipped by pytest in each environment. The scope is the relevant upstream test module per task. Each candidate is evaluated in a fresh Python 3.12 Docker container with networking disabled. Only the final target module enters the evaluator as candidate input. Test files come from the evaluator fixture. Public base tests remain visible to workers. The live job descriptions in matrix6.json contain no reference edits.

## Coordination controls

| Arm | Native activity |
| --- | --- |
| single | The root reads, edits and runs the syntax check. |
| delegate | A fresh writer child reads and edits. The root waits and checks. |
| reviewer | The root edits, then spawns a fresh reader for post-edit inspection. |
| swarm | An explicit two-agent swarm pairs a writer with an independent reader of the public tests. |
| collaborative | A two-agent swarm makes the reviewer wait directly for the writer before reading the shared file. |
| hierarchical | A lead child delegates to a grandchild, waits and reads the result before reporting. |

A normal CLI exit is insufficient. The runner also checks the scripted final message, expected thread operations, tool failures, syntax marker, changed file set and reference content. Analysis rejects incomplete matrices, duplicates and inconsistent final source digests. These deterministic scenarios exercise scheduling and message paths. They do not assess the quality of reviews, the usefulness of agent communication, simultaneous execution, independent worktree integration or remote isolation.

## Reproduction

From this directory, with Python 3.12, Node, Blood, Git and Docker available, run the following. The full calibration downloads pinned public sources and Python dependencies. It requires the pinned pib commit locally. Output is exclusive-create.

```sh
python3 -B -m unittest test_phase6 test_sandbox_contract
python3 -B phase6.py --run my-calibration.jsonl
python3 -B analyze6.py my-calibration.jsonl
```

The analysis defaults to the saved calibration. The model is always scripted. Docker image ID on the recorded run was `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`. The inherited grader refers to python:3.12-slim by tag. Record image identity when repeating.

## Handoff to the real-model pilot

Feed only the job description and public base to workers. Keep the same model, reasoning level, tool list, time limit and budget across arms. The live controller must log actual thread relationships, tool activity, cost and infrastructure failures. Reject topology deviations separately from code correctness. The 24 trials are paired calibration cases from two repositories, too few for general rankings.

The controller owns final integration. Stop writers, freeze the combined result and compute the manifest from the actual checkout. For each ID place candidate.py and manifest.json under exports/<id>/. Include id, base, changed (relative path list), tree (snapshot identity), final_tree (independently observed at handoff) and source_sha256 (raw candidate bytes). These are trusted controller observations. The scorer checks consistency and cannot prove provenance from a manifest supplied by an agent.

Run `python3 -B grade6.py exports` to score the matrix without requiring the candidate to match the reference solution. Missing or stale exports, extra changes and unchanged candidates are invalid. A failed assertion, an evaluator error and an invalid artifact are different outcomes. Do not promote the shell-only prototype to a native trial until the provider gates pass.
