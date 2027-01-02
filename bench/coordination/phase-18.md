# Phase XVIII · Does reliable handoff improve repairs?

**Retain the protection against overlapping waits and the event-driven handoff as separate candidates for review. Keep single-session implementation as the default.** The experiment measures collaboration on focused repairs. It does not establish whether the same approach scales to work that decomposes into independent subtasks.

## A–C. Architecture and scope

The River Pilot audit highlighted the difference between sending a reply, finishing delegated work and establishing that the result is correct. We kept pib's existing thread hub and the main session as Conductor. The changes are scoped to an isolated research build of 4180ea4 and a development bridge. No production daemon, new permanent manager or global inbox is required.

- The Blood overlay preserves the original pending wait when another wait or swarm request arrives from the same session. Only the second blocking request receives an error.
- The Blood reducer enforces roles, revision order, digest checks and edit eligibility. The pool bridge stores the event journal and operation receipts in SQLite, attaches relevant notifications to tool results and wakes blocked readers. Publication invalidates old edit rights. The controller runs one pool per assignment.
- The independent verifier applies exported changes in a new Daytona environment and evaluates named tests. An acknowledged diagnosis is never a successful repair by itself.

## D. Deterministic checks

The same scripted turn requested thread_swarm and thread_wait. Main remained blocked through the 12-second test limit. The candidate returned both worker reports and a response for the duplicate wait. The candidate passed all five selected native scenarios, including ordinary first-report and sibling waits. Linux lab output also records 32 concurrent readers, 32 deliveries of one operation, cancellation, timeouts, stale receipts, restart and an uncertain external effect. The 32 deliveries are controlled requests, not 32 paid model sessions.

In live traffic **none of 144 parent traces issued both tools in the same response**. The collision regression is deterministic evidence. It cannot explain a difference in live duration or success in this sample.

## E. Model comparison

Twelve previously validated SWE-bench Verified issues from Django, SymPy and Sphinx passed all 24 baseline/reference controls. Each ran once per build, prompt and model using native pib and the Anthropic and Mistral APIs at requested low effort. The host orchestrated the sessions. All repository edits and verification ran in Daytona. The sample uses an adapted grader and is unsuitable for official leaderboard comparisons.

| Dependency metric | Main + prior bridge | Integrated candidate |
| --- | ---: | ---: |
| Assignments with at least one failed read | 55/72 | 2/72 |
| Failed diagnosis reads, Haiku | 72 | 0 |
| Failed diagnosis reads, Flash | 155 | 2 |
| Assignments with confirmed receipt | 72/72 | 72/72 |
| Total project tool calls | 3,604 | 3,154 |
| Model sessions reaching 360 s | 4 | 2 |

The two remaining failed reads each waited 60 seconds for a diagnosis. Both subsequently obtained the required revision. The difference is fewer attempts to retrieve the same information. Both versions ultimately delivered every diagnosis. All six parent timeouts were Flash assignments. They count as failed attempts and have no measured completion time.

Both builds solved **19/72 (26.4%)**. The candidate won two pairs, lost two and tied 68. It gained Haiku solves on django-13195 and django-11400 and lost the ordinary pair on sympy-13091 with both providers. These are 12 repeated issues, not 72 independent issue draws. A single generation per condition cannot establish equivalence or a stable reduction in cost.

| Model | Main solves | Candidate solves | Main estimate | Candidate estimate |
| --- | ---: | ---: | ---: | ---: |
| Claude Haiku 5.5 | 7/36 | 8/36 | $0.2855 | $0.2911 |
| Mistral 5 Flash | 12/36 | 11/36 | $6.8945 | $4.9717 |
| Combined | 19/72 | 19/72 | $7.1799 | $5.2628 |

Observed API spend was 26.7% lower on the candidate. The savings came from Flash. Overall median recorded durations were 78.3 s and 76.8 s. With matched durations available for 67 pairs the median change was −2.2 s. The explicit swarm with required reproduction got slower by a paired median 13.9 s. Timing excludes provisioning and separate grading.

Main exported 64 patches and the candidate exported 68. One candidate patch on sphinx-9461 exceeded the independent 145-second test limit on two separate machines. It counts as a failed repair with an incomplete test verdict. No model retry was substituted. The other 131 exported patches yielded test results. Missing patches remain failures.

## Decision

Separate the small native wait guard from the larger experimental integration in any future PR. Preserve the end-to-end collision test. Keep bounded subscription and versioned acknowledgement available for real dependencies. Do not require a second worker for every issue. The next discriminating workload is a set of independent subtasks that must be integrated, with a single-worker baseline, a fixed budget and several repetitions. Add a stable operation ID from the native plugin boundary and a producer-terminal signal before relying on automatic recovery.

## Accounting

The audit reconciled 144 assignments, 72 candidate journals, 219 returned operation receipts and 303 remote labels across lab provisioning, controls, assignments and grading. No outstanding lease was found. One initial lab environment lacked the compiler and Node. It was released and a replacement provisioned before offline testing. The combined API estimate was **$12.4427** including $0.1346 in retained reservations for four Flash requests without final usage. This is local metering, not a provider invoice. Daytona credits are separate.
