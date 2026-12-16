# Roadmap

Status: **approved with Phase 0, 2026-12-15.** Dates are targets, not promises. The Mac and Windows tracks are kept apart: the Mac track can finish on its own, and the Windows track waits only for the laptop.

Who does what: **Claude** builds and tests in the cloud workspace and pushes to `main` (D8). **Kartz** runs the Mac checks, approves the gates, and does the Windows session on the friend's laptop.

```mermaid
gantt
  title ERP + HR integration roadmap (targets)
  dateFormat YYYY-MM-DD
  axisFormat %d %b
  section Mac track
  Phase 0 design (done)              :done, m0, 2026-12-15, 1d
  Phase 1 generator + mock API       :m1, 2026-12-16, 2d
  Phase 2 loaders to erp_raw         :m2, after m1, 2d
  Mac check 1 (Kartz)                :crit, m3, after m2, 1d
  Phase 3 staging + data quality     :m4, after m3, 2d
  Phase 4 warehouse + reconciliation :m5, after m4, 4d
  Phase 5 runner, freeze, proof      :m6, after m5, 3d
  Mac check 2 + Windows gate (Kartz) :crit, m7, after m6, 1d
  section Windows track
  EDW Phase 9 sessions 1-3 (EDW's, dates not set) :w0, 2026-12-16, 14d
  ERP Windows session (Kartz)        :crit, w1, after m7 w0, 1d
  section Back on the Mac
  Phase 7 README and docs            :m8, after w1, 2d
```

## Track A: Mac (cloud build, Mac checks)

Everything here runs in the cloud workspace or on the Mac. Nothing needs Windows.

| Step | Phase | What gets done | Who | Kartz's time | Target | Done when |
|---|---|---|---|---|---|---|
| A0 | 0 | Design: `architecture/00–04`, decisions, amendments, this roadmap | Claude | Review | 15 Dec ✔ | Gate approved |
| A1 | 1 | Generator (reads EDW's master files), Fusion-style mock API, defect manifest | Claude | — | 16–17 Dec | Phase 1 tests pass in the cloud; `reports/phase-1.md` |
| A2 | 2 | API loaders to `erp_raw`: paging, watermarks, page manifest, count checks | Claude | — | 18–19 Dec | Phase 2 tests pass; `reports/phase-2.md`; `checklists/mac-check-1.md` written |
| A3 | — | **Mac check 1** (A-06): replace the Phase 0 local folder with a git clone, set up `.env`, run the EDW pin check, generate, start the API, run one extract and the unit tests; paste the output back | **Kartz** | ~45 min | 20 Dec | Output matches the checklist's expected lines |
| A4 | 3 | `erp_stg` procs, about 50 rules in strict order, quarantine, journal-whole rule | Claude | — | 21–22 Dec | `test_defects_match_manifest` passes; `reports/phase-3.md` |
| A5 | 4 | `erp_dw` dimensions and facts, school keys, re-keying, reconciliation with amounts, business checks | Claude | — | 23–26 Dec | Phase 4 tests pass; `reports/phase-4.md` |
| A6 | 5 | Runner, full/incremental/resume/rerun, EDW gate, `test_edw_untouched`, schema freeze, `erp_proof.json`, `checklists/windows-phase6.md` | Claude | — | 27–29 Dec | Phase 5 tests pass; `reports/phase-5.md` |
| A7 | — | **Mac check 2 + Windows gate:** `make rebuild` on the Mac; its proof must match the cloud's; approve booking the laptop | **Kartz** | ~1 h | 30 Dec | Proofs match; Windows session approved |
| A8 | 7 | README, data dictionary, rendered diagrams, interview notes, real screenshots from Track B | Claude | Review | After B2 | Every README number traced to a report and SHA |

**Cut line (D2):** if Phase 4 runs past 27 Dec, invoices and suppliers (`FactInvoiceLine`, `DimSupplier`, the late-supplier test) move to "later" and Phase 5 starts on time. Budget against actual and all HR work stay.

**What the Mac needs before A3:** EDW's container running with `EduDW` loaded (EDW's `make rebuild`, already proven in EDW Phase 7) and EDW's generated files in its `datasets/landing/`.

## Track B: Windows (friend's laptop)

Everything here runs on the Windows 11 laptop. It starts only when **both** of these are true: EDW's Phase 9 is finished on that laptop, and A7 is approved.

| Step | What gets done | Who | Time | Starts after | Done when |
|---|---|---|---|---|---|
| B0 | **EDW's work, not this project's:** EDW Phase 9 session 1 installs SQL Server 2022 CU28, SSMS, Visual Studio + SSIS extension, Python 3.12, ODBC 18 and Git, and restores `EduDW`; session 3 sets up EDW's Agent job | Kartz (EDW checklist) | EDW's ~7 h | EDW's `.bak` uploaded to Drive (not confirmed yet) | EDW `windows-phase9.md` done |
| B1 | **ERP Windows session**, following `checklists/windows-phase6.md` (written in A6): clone the repo, `.env`, EDW pin check, deploy the `erp_*` schemas into the restored `EduDW`, generate and start the API, build `ErpMaster.dtsx` live with Claude, run a full batch through it, compare checksums with `erp_proof.json` (**screenshot**), create the "ERP nightly" Agent job an hour after EDW's, run it once, check its history (**screenshot**) | Kartz, with Claude live | ~2.5 h | B0 and A7 | DoD 9 and 10 proven |
| B2 | Commit `ErpMaster.dtsx`, the project file and screenshots back to GitHub from the laptop | Kartz | ~10 min | B1 | Files on `main`; A8 can start |

Nothing moves between machines except through GitHub (A-04): no `.bak`, no Drive upload for this project.

## Dependencies and risks

| Risk | Effect | What happens |
|---|---|---|
| The laptop isn't free, or EDW Phase 9 slips | Track B waits | Track A still finishes by 30 Dec; Phase 7 waits for B2 |
| Pro usage is tight (Parity's loop has priority) | Build steps slip | Claude builds in interactive sessions you start; above ~80% of the weekly limit, only planning and review (`orchestrator-portfolio/_shared/priority.md`) |
| Holidays (24–26 Dec, 31 Dec–1 Jan) | Fewer sessions | Only A3 and A7 need you; everything else can run when you start a session |
| EDW's frozen schema changes through an amendment | ERP's foreign keys may break | `make edw-check` fails at the first command (ERP-DEC-11) |

## Your hands-on time

Mac checks about 1.75 h, the Windows session about 2.75 h, and gate reviews about 1 h: **about 5.5 hours** in total. The rest of the brief's 15–22-hour estimate is Claude's build time, which draws on your Pro usage.
