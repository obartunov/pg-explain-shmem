# Shared Memory Explain — STATE

Date 2026-12-04. Stage SHMEM-EXPLAIN-001. **SUCCESS — feasibility of a small offline report patch**, not product acceptance. No remote Git mutation. Prior SHMEM-LOCK-001 evidence and STATE remain authoritative for lockless-mode counterexamples.

## GOAL
Explain canonical main shared-memory size calculation before allocating the segment or starting the server. Include named requests, padding/contribution, reserve, ShmemIndex, legacy requests, final rounding, total bytes and huge-page requirement. Preserve all normal startup and `-C` semantics. Reuse canonical calculation and existing PGDATA interlock for this candidate.

## NON-GOALS
No lockless or independent estimation context, synthetic copying of arbitrary PGDATA, new PID protocol, allocator/ABI/catalog/WAL changes, runtime memory attribution, actual huge-page availability guarantee, arbitrary preload side-effect guarantees, production support/backport. No JSONB/VR changes.

## TARGET / TESTED BASELINE / R0
Target upstream master; prior inspected master e5215b83a4d8309f6a2aac985cdca4ec8291fa5a. Tested fixed snapshot f03a0f879631d2e310f01d9bf0016d5298f4dbe0 (20devel), not a current-master or PG19 runtime build. Prior static comparison REL_19_STABLE b62bebaea2b1381aef80d4a74bf257fe294591d1 in SHMEM-LOCK-001. Dev kit restored and verified as in preceding stage, SHA256 4b784e158eaced17683a6f4c294505b0d2d6cc6fafc7b93ccb3ed59d4e6705b9. Linux x86_64 Debian 13, GCC 14.2, --enable-debug --enable-cassert --without-readline. Stock binary SHA256 64e22618c431aaf2ca0fb5248e0b409b2e16c20adb653de2d0c5d3f04c642acd; candidate binary SHA256 e78f7db2b4102102b84d18ca44773dcd0e0e0b5de9f29307400929a243b3feff. Local tracked-file baseline commit 84253b6 is not upstream history. Patch order: `0001-explain-shmem.patch` only, SHA256 80d7ce4820eda8d7356eb7c4aca8acfbc0fdbe98a01b4712667f84df978c89f3. `git diff --check` passed. Built and installed backend, reused matching stock frontend and contrib binaries; smoke test passed. Restored protocols v6, RCP v1, dev handoff v2; prior evidence hash checked. No upstream download.

## IMPLEMENTATION
7 files (+154/-5), of which 6 core files (+120/-5) and 34 lines docs. Optional StringInfo report sink flows through existing size calculation; existing signatures retained via wrappers. CLI handled in PostmasterMain, calls shared GUC initialization, prints after WAL consistency checking and exits before CreateSharedMemoryAndSemaphores. Existing data-directory lock acquired and removed through normal exit handling. No new file management. TSV-like four-column entries and two-column footer; extension names escape tab/newline/CR/backslash. stdout failures detected. `-C` plus `--explain-shmem` rejected. No claim of stable output protocol.

## EVIDENCE / R1–R4
- Nine stopped-report cases, each compared against stock/patched rounded `-C` outputs, exact actual size from both normal server starts with `huge_pages=off` (sum allocated_size incl. unused memory), actual named size dictionaries equal, sum of report contributions exact, no persistent regular file path/content change in tested PGDATA after report. Cases and byte totals: default 159793152; shared_buffers=512MB 587481088; max_connections=300 176152576; max_locks_per_transaction=256 166395904; wal_buffers=4MB 159793152 (same as auto); min_dynamic_shared_memory=32MB 193347584; pg_stat_statements 162185216; mixed legacy+new+pg_stat_statements 162267136; wal_buffers=16MB 172392448. Raw per-case logs in logs/, matrix-{1,2,3}.log. The exact estimate need not predict each actual allocation's padding.
- Mixed extension probe: legacy 65536 bytes, named 113/12345 bytes, second alignment 4096. Callback counters from logs show legacy and named callback once each and no init callback during report; normal server init succeeds; escaping verified. Named actual allocations equal stock and patch. Raw `probe.c`, `matrix-mixed.*`.
- `special.log`: huge_pages=try/on and explicit huge_page_size=1GB calculation agree with stock/patched -C; 77 at 2MB, 1 at 1GB default configuration. No huge-page-backed server started. Invalid max_connections, missing library, -C conflicts both orders, invalid late wal_consistency_checking, callback ERROR, stdout /dev/full fail with no report and no residual PID; help flag present.
- `concurrency.log`: live server excludes report, PID bytes unchanged, SQL works and ordinary -C works. Delayed report excludes competing report and ordinary startup; PID bytes unchanged. pg_ctl status still says running (known inherited problem). SIGKILL of own test report leaves PID; next report succeeds and removes stale lock. SIGTERM cancellation behavior inherited from prior stage, not retested in this stage. No claim of transparent monitoring.
- R3: Frida wheel restored, UID 1000 equals backend owner, attach, 3 hook calls, detach and SQL=1 PASS (`frida-smoke.log`). New report trace (`trace-startup.log`, `trace-startup.py`): 12 hooks resolved, 1 missing internal CalculateShmemSizeInternal symbol; 89 selected events, 80 ShmemRequestInternal calls, one ShmemCallRequestCallbacks and one ShmemGetRequestedSizeWithReport; zero observed CreateSharedMemoryAndSemaphores and ShmemInitRequested calls with hooks installed; UnlinkLockFiles once. Backtraces show mixed probe request symbols and ordinary named callback sources. No exhaustive syscall audit. Static control flow and independent oracle complement trace.
- R4: inherits historical analysis in SHMEM-LOCK-001 (2021 runtime-computed -C, 2024 docs, PG19 new shmem API); no new claim of novelty or exhaustive prior-art search. Source anchors: PostmasterMain, InitializeShmemGUCs, CalculateShmemSize, ShmemGetRequestedSize, miscinit.c lock ownership. Full source reference prior STATE.

## OBLIGATION GRAPH (delta)
| Obligation | Oracle/workload | Status |
|---|---|---|
| Sum of contribution rows equals requested total | nine configurations, exact independent stock/patched actual sum | GREEN tested |
| Preserve ordinary startup and -C | stock/patch named sizes and totals, smoke, ordinary -C while live | GREEN tested |
| Report uses one request pass, no allocation/init | mixed extension logs + selected trace | GREEN tested |
| Legacy aggregate, names, alignment represented | synthetic probe and pg_stat_statements, escaped name, DSM reserve case | GREEN tested |
| Huge-page requirement same as normal estimator | stock/patch -C, explicit and default sizes | GREEN tested; actual huge pages YELLOW |
| Real PGDATA mutual exclusion and owner cleanup | live/delayed/error/SIGKILL probes | GREEN tested; immediate SIGKILL cleanup RED by design |
| Report has no persistent file content/list changes | before/after regular-file hash snapshots, tested configs only | GREEN limited; arbitrary extension purity YELLOW |
| Accurate external server status during estimation | pg_ctl status during delayed report | RED inherited |
| Strict no temporary PGDATA writes / usable live PGDATA | existing lock | RED for this variant; separate context not implemented |
| Cross-platform/EXEC_BACKEND/native TAP/upstream PG19 runtime | not tested | YELLOW |

## R6 / DECISION
See TEODOR-REVIEW.md, simulated same-context reviewer, not actual Teodor. Candidate is sufficient to establish minimal offline feasibility; no new architecture or generalized estimator necessary. Retained PID protocol deliberately; strict no-PGDATA-write obligation not met. User acceptance of offline/PID contract remains a separate decision. No broader refactor until this choice; if strict contract retained, explore explicit independent input context separately, never silently bypass lock. No production recommendation.

## ARTIFACTS
`0001-explain-shmem.patch`, `test.py`, `probe.c`, Frida scripts, raw logs, `README.md`, `TEODOR-REVIEW.md`, this STATE.md, SHA256SUMS. Original baseline dev kit required for reproduction; no full redundant kit. Previous SHMEM-LOCK-001-evidence.tar.gz remains separate. Local output artifacts downloadable; no remote GitHub or explicit Library write performed. Server stopped at final checkpoint.

## NEXT / HOLD
Review/choose CLI and transient PID semantics with user, then native TAP and port/check exact selected upstream branch. If offline behavior accepted, refine patch for upstream style and run broad regression/cross-platform checks; do not present current prototype as production-ready. No new external security HOLD; existing unrelated HOLD entries untouched. Separate independent estimation mode remains open.
