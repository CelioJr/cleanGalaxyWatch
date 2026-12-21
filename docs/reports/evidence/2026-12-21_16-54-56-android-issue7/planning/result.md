---
role: mobile_qa_planner
run_id: 2026-12-21_16-54-56-android-issue7
status: BLOCKED
started_at: 2026-12-21T16:54:56-04:00
ended_at: 2026-12-21T17:01:54-04:00
artifacts:
  - docs/reports/evidence/2026-12-21_16-54-56-android-issue7/planning/result.md
blockers:
  - Owner has not completed two baseline reference workouts.
  - Owner has not confirmed whether Gemini on the watch is unused.
  - No package write is authorized for QA.
defects: []
---

## Conclusion

Execution plan and cases are ready. Device execution and profile publication are blocked by the missing owner baseline and package-write authorization. The Google assistant stage also needs the owner's Gemini confirmation. No watch operation was performed in this planning run.

## Completed

- Converted issue #7 and the README workflow into ordered, observable cases.
- Defined private evidence, stop, rollback, and publication gates.

## Skipped

- Device inventory, workouts, package changes, rollback, and final report.

## Observations

- README requires two 30-minute workouts before and two after optimization, under matching conditions.
- `watchctl.py` has read-only inventory and plan commands, private snapshot/journal/measurement state, interactive apply/rollback, and comparison rules.
- The owner marked voice assistants, Bixby, Google Assistant, watch payments, and Samsung Internet unused. A prior read-only inventory found four corresponding active packages; Samsung Internet was absent. The public reviewed catalog has four high-risk, separately staged candidates for one exact SM-R860 build.
- Repository worktree already has unrelated changes in `scripts/watchctl.py` and `tests/test_inspect.py`; this planning handoff does not touch them.

## Inferences

- The owner has already selected dispensable functions and the four package associations have been reviewed. Each live preview and high-risk group still needs owner review and exact confirmation. The Google package is currently identified as Gemini on Wear OS, so that stage needs an explicit Gemini-use decision.
- A complete rollback demonstration should restore all recorded operations and verify their pre-application states. A later optimized profile requires a fresh approved application and post-application checks.

## Sources

- GitHub issue `CelioJr/cleanGalaxyWatch#7`, read 2026-12-21.
- Repository `README.md`, `scripts/watchctl.py`, `.gitignore`, `examples/candidates.sm-r860-reviewed.json`, and `.agents/skills/galaxy-watch-optimization/SKILL.md`.
- Global `mobile-qa/SKILL.md` and `references/planning.md`.

## Assumptions

- Android/Wear OS only: connected Galaxy Watch 4 SM-R860 over ADB Wi-Fi; actual Android version and build must be read from inventory.
- Owner performs workouts and confirms on-watch and phone observations. QA can record/review evidence but cannot infer pass from CLI exit status.
- Private CLI state remains outside Git in the default macOS Application Support directory. Share only redacted summaries; do not commit raw ADB output, IDs, snapshots, personal local catalogs, journal, measurements, screenshots with personal data, or comparison JSON. The reviewed candidate catalog under `examples/` is public and contains no raw inventory or watch identifier.
- Package application is a future owner-approved action, outside this planning run.

## Plan

**Title / ID / date / owner:** Galaxy Watch 4 issue #7 real-device validation / `2026-12-21_16-54-56-android-issue7` / 2026-12-21 (-04:00) / mobile QA coordinator and watch owner.

**Objective:** Establish whether an owner-selected, reversible package profile improves workout battery drain or responsiveness without losing Samsung Health recording, heart rate, GPS, phone sync, notifications, calls, or updates.

**Scope:** Real inventory and candidate review; baseline workouts; snapshot; staged owner-approved application; quick essential-function checks; complete rollback; reapplication if an optimized final profile is desired; after workouts; comparison; sanitized publication decision. No feature implementation, package discovery by guesswork, personal-data backup, system update, or unapproved write.

**Risks and priorities:** P0 identity/build mismatch, essential-function regression, inability to roll back, private-data exposure; P1 unreliable workout comparison or no measured gain. Stop any application on build/identity change, conflicting package state, failed write, or essential-function failure. Recover ADB before rollback; do not claim restoration until observed.

**Matrix:** One physical Galaxy Watch 4 SM-R860 on its observed Android/Wear OS build, paired phone and same Wi-Fi network, macOS/Python 3.9+ and `adb` on PATH. Record sanitized version/build labels in private state; no other variants covered. Types: device functional, recovery, 30-minute performance/battery comparison, privacy review. No Expo/React Native gates apply to this Python CLI and watch workflow.

**Prerequisites and data:** Owner provides two completed baseline workouts under a repeatable protocol (same activity, 30 minutes, comparable route/GPS, display, connectivity, health settings, and phone arrangement), starting/ending battery, 1–5 responsiveness, and all essential checks. ADB shows exactly one target watch. Recheck live model/build against `examples/candidates.sm-r860-reviewed.json` (SM-R860, `BP2A.250325.020.R860XXS2JZG3`); never use it on another build. Owner has marked Bixby, Google Assistant, voice assistants, payments, and Samsung Internet unused, but must clarify Gemini before its stage. Keep connection address and raw identifiers private.

**Entry:** Real watch connected and identified; owner baseline complete; candidate catalog reviewed; explicit owner approval before each package-write stage. **Exit:** Four comparable workouts recorded; all essentials pass; rollback demonstrated and verified; comparison inspected; private-data review complete; profile published only if the CLI validation criteria pass and owner reviews the sanitized profile. Otherwise report `BLOCKED` or `FAILED`, with no validated profile claim.

**Expected evidence:** Redacted inventory and plan summary; private CLI state paths and timestamped records; owner workout checklists; stage approvals and observed quick checks; rollback state verification; comparison summary; Git privacy check. Public report excludes raw identifiers and private files.

**Cleanup:** On any failed essential check or unconfirmed operation, stop stages and use `rollback --all` after restoring ADB connectivity. If total rollback is incomplete, retain journal privately and report `BLOCKED`; do not continue application. A final optimized profile may require a new approved staged application after the rollback demonstration, with quick checks repeated before after-workout sampling.

## Test cases

### GW7-01 — Identify watch and review candidates

Priority P0; covers real-inventory and candidate approval requirement. Platform: Android/Wear OS, one physical SM-R860; environment: macOS with ADB Wi-Fi. Prerequisite: owner-connected watch, exactly one ADB device. Test data: reviewed public catalog scoped to the exact model/build.

1. Run `adb devices -l`, then `python3 scripts/watchctl.py inspect`; retain raw output only privately.
2. Confirm model, OS/build, fingerprint, and enabled packages are populated and correspond to the watch; stop if unknown or wrong.
3. Compare live model/build to the catalog's exact target. Review its four high-risk associations and separate groups; confirm Samsung Internet remains absent. Ask the owner whether Gemini on the watch is also unused before including the Google stage.
4. Run `python3 scripts/watchctl.py plan --catalog examples/candidates.sm-r860-reviewed.json --dispensable bixby --dispensable google-assistant --dispensable payments`. Confirm only the four reviewed active packages appear and essentials are absent. If Gemini use remains unconfirmed, exclude `--dispensable google-assistant` from any later apply.

Expected: exact matching watch and build, reviewed candidate preview, no write. Evidence: redacted inventory and plan notes, Gemini decision. Postcondition: no package state changes.

### GW7-02 — Record two baseline workouts

Priority P0; covers two before measurements and essential preservation baseline. Same platform/environment; prerequisite: GW7-01 and agreed 30-minute protocol. Test data: two distinct owner workouts.

1. Before each workout, note conditions and starting battery privately.
2. Complete a 30-minute Samsung Health workout and check recording, heart rate, GPS, phone sync, notifications, calls, and update availability; note ending battery and responsiveness 1–5.
3. Run `python3 scripts/watchctl.py measure record --phase before` after each workout and enter actual observations. Repeat for the second workout.
4. Verify the two private records correspond to the same watch/build and comparable conditions.

Expected: two complete, comparable baseline records with observable essential outcomes. Evidence: private measurement records and redacted checklist summary. Postcondition: no package write. Any missing record blocks application.

### GW7-03 — Snapshot and stage an approved group

Priority P0; covers snapshot, owner approval, and staged application. Same platform/environment; prerequisites: GW7-01/02 complete, exact matching stable build, reviewed group, explicit owner authorization for the actual write; confirmed Gemini is unused before group `03-google-assistant`. Test data: one of four high-risk groups in catalog order.

1. Run `python3 scripts/watchctl.py snapshot` once; confirm its private path and pre-change enabled states.
2. Preview the group again. Have owner review names, reasons, risks, and group contents.
3. Run `python3 scripts/watchctl.py apply --catalog examples/candidates.sm-r860-reviewed.json --dispensable <function> --group <group>` for the next approved group in order: `01-bixby-wakeup`, `02-bixby-agent`, `03-google-assistant`, `04-samsung-pay`. The owner enters the exact group confirmation; QA does not enter it for them.
4. Reinspect and confirm each recorded operation has the intended state; stop on conflict, unconfirmed write, or changed identity/build.

Expected: only approved candidates are disabled for user 0, journaled against the snapshot; other packages retain state. Evidence: private snapshot/journal and redacted stage/approval notes. Postcondition: proceed immediately to GW7-04; do not start another group yet.

### GW7-04 — Quick check essential functions after every stage

Priority P0; covers essential-function safety. Same platform/environment; prerequisite: each GW7-03 stage. Test data: controlled call and notification, short location and Health checks.

1. On watch, open Samsung Health and confirm workout recording starts, heart rate appears, and GPS fixes/records location.
2. Confirm phone synchronization, delivery of a test notification and call, and ability to check update availability.
3. Record observed result for each function. If any fails, stop further stages and execute GW7-05.
4. Only after all pass may the owner approve a further group, repeating GW7-03 and this case.

Expected: all seven essentials work after each group. Evidence: redacted stage checklist; private screenshots only if needed. Postcondition: no unreviewed next stage.

### GW7-05 — Restore connection and demonstrate complete rollback

Priority P0; covers full rollback and ADB recovery. Same platform/environment; prerequisite: one or more journaled applications. Test data: actual journal operations.

1. If disconnected, re-pair/reconnect using the watch's current Wi-Fi address and verify `adb devices -l` shows exactly the intended watch; keep address private.
2. Run `python3 scripts/watchctl.py rollback --all`; review reverse-order preview, enter `ALL`, then each exact package confirmation requested.
3. Reinspect and compare affected package states against the private snapshot; verify essential functions again.
4. If any rollback is unconfirmed or incomplete, retry only after reconnection/review and record blocker; do not claim restoration.

Expected: all CLI-recorded changes restored to original states, journal reflects rollback, essentials work. Evidence: redacted before/after state comparison and private journal. Postcondition: watch at baseline package state. If evaluating a final optimized profile, owner must repeat GW7-03/04 with fresh approval before GW7-06.

### GW7-06 — Record two after workouts and compare

Priority P0; covers after measurements and gain/safety gate. Same platform/environment; prerequisite: owner-approved optimized stage active with GW7-04 passes, same watch/build and protocol as GW7-02. Test data: two distinct after workouts.

1. Repeat the GW7-02 30-minute protocol twice, observing all seven essentials, start/end battery, and responsiveness.
2. Run `python3 scripts/watchctl.py measure record --phase after` for each actual workout.
3. Run `python3 scripts/watchctl.py measure compare` and privately inspect `--json` if needed.
4. Verify full two-plus-two sample, comparable conditions, identity/build, separate battery/responsiveness results, and validation flag.

Expected: comparison accepts four complete records. A validated profile requires all essentials passing, at least one measure improved, and neither measure regressed. Missing data, mixed results, no gain, or failure yields no validated profile. Evidence: private records/comparison and redacted summary. Postcondition: retain or roll back profile per owner decision and results.

### GW7-07 — Review privacy and publication

Priority P0; covers sanitized publication. Platform/environment: repository and local private state; prerequisite: GW7-05/06 results. Test data: proposed public profile/report.

1. Inspect `git status --short` and proposed diff; verify `.local/`, private snapshot, journal, measurements, comparison JSON, raw ADB logs, connection details, fingerprint, and personal screenshots are absent.
2. Draft only sanitized variant/build, selected dispensable functions, stage outcomes, four-workout aggregate comparison, essential-check outcomes, rollback and ADB recovery instructions, and limitations.
3. Publish a reviewed profile only when GW7-06 validates it and owner approves the specific publication. Otherwise report findings without a validated-profile claim.

Expected: public material is sanitized and makes no unsupported validation claim. Evidence: reviewed diff and publication decision. Postcondition: private data remains outside Git.

## Execution order

GW7-01 → GW7-02 (twice) → GW7-03 → GW7-04 (repeat per group) → GW7-05 → owner-approved GW7-03/04 reapplication if retaining optimization → GW7-06 (twice) → GW7-07. At every write failure or essential regression, stop and prioritize GW7-05.

## Unapproved coverage suggestions

- A second Watch 4 build or variant would test portability, but is outside issue #7's current single-device scope.

## Next action

Owner completes the two baseline workouts and supplies their private measurement outcomes, and confirms whether Gemini is unused. Coordinator then schedules Android execution only after package-write scope and group approvals are explicit.
