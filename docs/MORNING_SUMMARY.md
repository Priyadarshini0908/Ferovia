# Digital signature removed (23 Dec 2026, on your request)
- **Removed:** the "Digital signature" section of My account in the web app and the phone app (card, pad, Clear, Save, Remove, saved-signature display); the signature under verified samples on the phone; the signature image in the PDF report (the "QC verified, name, date" text stays); the API endpoints `api/auth/signature/` and `api/batches/<id>/samples/<id>/signature/` (they now answer 404) and the activity-log entry "Saved the digital signature"; the phone's `signature_pad.dart`; the web pad code and its CSS.
- **What else depended on it:** the PDF report table cell; the phone's sample card; the activity log rule; the profile page's data loading (both apps); backend tests (signature API, verifier signature, PDF with a signature), phone tests (pad, saved signature, white bar, themed box, section titles), the web Selenium dark-box test, the login-suite profile test, the button-sweep skip list, and five docs (README, CODE_MAP, FEATURE_PARITY, flutter README, VIVA_PREP). Nothing else read the stored signature. All of those tests were rewritten to assert the section is gone (and that the app never asks for a signature), not deleted.
- **Decision for you:** I did **not** drop the database table `core_usersignature` that holds the saved signature images. Dropping it needs a migration that runs on the live database during the Render deploy, destroys the stored images for good, and the live database has no backup. The model is still in `backend/core/models.py`, marked unused; nothing can read or write it. If you want it gone, say so and I will add the migration (the images are not recoverable afterwards).

---

# Morning summary, 23 Dec 2026 (after the demo-day evening): what was done, real numbers, what is open

## Read this first
- `main` has everything up to the commit "Items 4,6,7,8,11,12,13" (92fcde6). The phone app on the device was rebuilt from that commit.
  A later round (below: button sweep, overflow, message wording, Home role once, stale-element fix) was pushed afterwards; see the last line of this section for its commit and CI state.
- **Live backend:** I cannot sign in to the live backend from here (no password). Evidence it deployed: the full Selenium suite ran against the live site at 92fcde6 (735 tests, 734 passed, 1 failed). That suite includes the reopen test (needs the new "who, when, why" line from the server) and the check-data test (needs the new wording), and both were among the passed. The one failure was a 320 px overflow on Home (fixed since).
- **Items you must still do yourself:** (1) `FEROVIA_ADMIN_PASSWORD` + `python scripts/live_fixups.py --apply` (removes Check0908, fixes the impossible SCE-001 sample); (2) decide the questions at the end of this section.

## What changed since the evening list
| Area | What | Web | Phone |
|---|---|---|---|
| Gates | readings, lab samples, measured values refused by the server unless Running/Paused; forms shown disabled with the reason | yes | yes |
| Reopen | confirmation + required reason (server 400 without, 403 without `batch.reopen`), stored with the activity entry, shown on the batch | yes | yes |
| Frozen record | Completed/Downstream/Released say so, tab reads "Process record" | yes | yes |
| Check data | names the two samples and values; button opens them highlighted in Process | yes | yes |
| Organism filter | dropdown of existing organisms; empty result names the filters and offers Clear | yes | yes |
| Profile | role once; no repeated Employee ID/Designation/Department; counters show a dash where the role cannot produce them; QC verified counter on the phone | yes | yes |
| Home | "Signed in as <name>" with the role once, in the badge | yes | yes |
| Desktop sidebar | logo, user, role badge, sign out, sync chip, theme toggle, version; empty top bar hidden | yes | not applicable (phone app has no desktop layout) |
| Messages | server errors say what is wrong and what to do (403, 404, 5xx, offline, CSV row errors "Row 3: ph: ...") instead of `rows: [object Object]` | yes | yes |
| Overflow | Home task cards and the batch name wrapped badly at 320/360 px (found in CI, not locally) | fixed | no overflow found |
| Buttons | every button pressed as every role (see below) | yes | yes |
| Edit sample | the phone's form title now says which sample ("Edit sample at 6 h"), like the web | yes | yes |
| Disabled controls | disabled forms and the pager carry the reason as a tooltip | yes | n/a |

## Button sweep (item 5)
- **Web:** `tests/test_16_every_button.py` presses every visible button as Engineer, Operator, QC and Admin on 11 screens (Home, Batches, Alerts, Settings, completed/running/planned/downstream/released batch pages and tabs): about 1,250 presses in the first run. Each must produce something visible (page change, dialog, message, new content, a request, a scroll) or, if disabled, say why. Findings: the pager's disabled Prev/Next said nothing (now a tooltip), disabled sample/reading forms had the reason only beside them (now on the button too). The "Import CSV" buttons open the browser's file chooser, which cannot be observed, so they are not pressed.
- **Phone:** `test/every_button_test.dart` does the same on a tall viewport: 4 roles x (4 pages + 3 batch tabs x 4 batch states) = 76 scenarios, no button without a visible effect. The jump bar (1 Upstream, 2 Readings, 3 Samples) legitimately changes nothing when the whole page is already on screen.
- **Not pressed by the sweep** (they change data; each has its own test): lifecycle steps, release, abort/delete confirmations, sign out, reset password, deactivate, report download, acknowledging alerts, file pickers.
- Buttons that open a form further down: the sample Edit button scrolls to the form and the title says which sample (both apps). Upstream/downstream editors open as dialogs with titles.

## Test numbers (real runs, on the final code)
- Backend: **585 passed**, 0 failed.
- Flutter: `flutter analyze` clean, **266 passed**, 0 failed (includes 24 overflow cases and 76 button-sweep scenarios).
- Selenium (Python, local, 4 workers): **1057 passed, 1 failed, 2 skipped** of 1060. The failure (`test_cleared_storage_requires_login`) timed out waiting for the login page once under load; it passes alone (3 of 3). I do not know the cause; it is not a blind retry, I left it visible.
- Selenium login suite: **468 passed, 0 failed**.
- Branch and `main` CI at 92fcde6: Security Review, login suite, load test, Android E2E and the live-site Selenium run all green except the live-site run's single 320 px overflow (fixed).

## Stale-element failures (the three flaky tests): cause and fix
The app draws a page, fetches its data, then draws it again. The test helpers found an element, then checked or clicked it; when the redraw landed in between, Selenium raised `StaleElementReferenceException`, and its wait does not treat that as "not ready yet". Fix in `selenium-tests/helpers.py`: the wait ignores a stale node and looks the element up again until the same deadline; `click` and `type_into` re-find the element if it goes stale between finding and using it, and still fail with the real error at the deadline. No blind retries were added. After the fix the three tests passed 3 of 3 in a full-file run with no reruns.

## Still open / not done
- **Messages (item 3) are only partly done:** the generic error mapping (offline, 403, 404, 5xx, rate limit, CSV rows) and the batch-list empty state are done in both apps. I did not review every individual empty-state sentence in every screen.
- **Kotlin app:** not changed tonight (the Android E2E suite targets it and is green).
- **Live data fixups** need your password (above). The live "flagged" batch gets the new check-data wording only after a seed (already happened at deploy for FERM-2026-003 as far as the live test shows).
- **Item 10, dedicated Selenium account:** not done (needs a new Render variable and a GitHub secret).
- `readings_sample.csv` imports only into a Running batch (new rule); a freshly imported DEMO-CSV batch is Planned.
- A batch whose organism is not among the organism presets can only be found by search, not the new dropdown.

## Decisions for you
1. Should the Selenium suite get its own account (needs you to add a Render env var and a GitHub secret)?
2. The sweep and overflow tests add about 3 minutes to the local Selenium run (9.4 min total with 4 workers). Keep them in the live "Web CI/CD" run, or run them only locally?

---

# Morning summary (demo day, 22 Dec 2026): what the overnight review did

Written at the end of the night's work. Everything below comes from runs I actually did; where I could not check something I say so.

## Where things stand
* **`polish` is merged into `main`** (merge commit `f6cc9f4`), after every run I could start on `b77980a` was green: Android E2E (full, 8 shards) **395 passed, 0 failed, 3 skipped of 398, gate PASS**, login suite green, Load Test (k6) green, Security Review green. Selenium-on-live-Pages, Publish web app, Web CI/CD and All Tests are tied to `main` by design (they publish to or test the live site), so they could only run after the merge.
* **After the merge:** Publish web app green. The Android E2E run on `main` (`f6cc9f4`) passed again: 395 passed, 0 failed, 3 skipped, gate PASS, 1 automatic rerun. Login suite green. Web CI/CD (Selenium on the live site) first showed 3 failures (below); the final version of it on `cee29b7` is **703 passed, 0 failed, 2 reruns on the live site**.
* **GitHub Pages incident (not caused by the code):** the first "pages build and deployment" after the merge timed out inside GitHub (`syncing_files`, the `gh-pages` branch has about 11,500 report files). I re-ran it; it was superseded by the next deployment, which succeeded. The failed attempt stays in the Actions history. The latest Pages deployment is green and the live site serves the new `app.js`.
* **Android E2E on `main`:** the last full run is green on `c754b32` (below). The run before it: commit `e65c556`: **394 passed, 1 failed, 3 skipped of 398, gate PASS** (the workflow shows green because the one failure is non-critical). The failure was `test_afie.py::test_ai_high_risk` (`afie_ai_summary_text` not visible: a timeout waiting for the AI summary on the CI backend). The same test passed in the three earlier full runs and that commit changed no Android code (only web CSS and tests), so I treat it as a timing flake, but I did not hide it: GitHub would not let me re-run that run, so I started a fresh full run on `main` (commit `c754b32`, dispatched by hand): **395 passed, 0 failed, 3 skipped of 398, gate PASS**, so the flake did not recur. Later commits only touched `selenium-tests/`, `docs/` and `README.md`, which that workflow ignores, so it does not re-run for them.

## Live site and phone (honest status)
* **Render backend:** `/api/health/` answered 200 after the deploy (a 502 for about a minute while it restarted). **I cannot see Render's deploy log, so I did not see the migrations run or `seed_demo` print.** Evidence they ran: the live-site Selenium run (703 tests, it logs in with the CI secrets and uses the lifecycle API on the live database) passes. If you want proof, open Render > Logs for the deploy.
* **Live batch count: I did not read it.** I have no live login. Expected: **6 demo batches** on Batches and Home, plus your own **SCE-001** (a seventh) and **Check0908** until you delete it. To delete it and the impossible SCE-001 sample: `python scripts/live_fixups.py` (dry run) then `--apply`, with `FEROVIA_ADMIN_PASSWORD` set in your shell. Nothing on the live data was touched by me except what `seed_demo` does on deploy.
* **Web:** https://priyadarshini0908.github.io/Ferovia/ serves the new build (verified: the live `app.js` contains the new Home list and the live Selenium run passes).
* **Phone (Flutter):** release APK built from `main` pointing at the Render backend and **installed on your connected phone (`adb install` printed Success)**. I did not open or drive it (I do not touch the phone beyond installing). First thing you will see: the **Ferovia login screen** (icon, name, tagline). The first sign-in can take 30-60 s while Render wakes up.
* **APK release:** GitHub release **v1.1.0** published with `ferovia.apk` (the Flutter app, 54.5 MB, debug-signed). `releases/latest/download/ferovia.apk` now serves it (checked: HTTP 200, 57,198,373 bytes). The README has the new QR (`docs/qr/ferovia-apk-qr.png`) pointing at that link. I could not scan the QR with a phone camera; it was generated with the `segno` library from the exact URL.

## What I reviewed and fixed
1. **Web, all four roles at 320x568, 360x740, landscape, 1280 and 1440:** a script visited Home, Tasks, Batches, four batch pages x four tabs, Alerts, Settings, Organisms, Roles for each role and size and looked for sideways overflow, "null/NaN/undefined/test" text, lowercase status words and tofu boxes. Result: no overflow, no lowercase status words, no placeholder text (the one "NaN" hit was the real chemical NaNO3).
2. **Flutter, four roles at 320x568, 360x740 and landscape:** the same walk against a real local backend (Home, Batches, Alerts, Settings scrolled, FERM-2026-001 and -003 with Process/Analysis/Downstream tabs): **no overflow or layout exceptions, no wording problems**. The walk crashed on my harness when it tried to open FERM-2026-008, so that one batch was not covered by this scan; it was covered by the earlier screenshot round.
3. **Real bug found by the live-site Selenium run, fixed:** the batch tab row was 15 px too wide on a real 360 px window (Linux Chrome with a classic scrollbar). My local desktop Chrome never goes that narrow, so the old narrow-screen tests were not testing what they claimed. The tabs now shrink to the row by construction (CSS), and the test uses an emulated viewport. Another test (`checklist uses drawn boxes`) failed only on the slow live server and now waits for the checklist. A third failure was my own test leaking its emulated viewport into the next test; fixed by clearing it.
4. **Docs:** README install section (release QR, link), real test table; `docs/RELEASE.md` says v1.1.0 is current; the model card says plainly that its "app's own batches" check was measured on the 18 Dec seed and not re-run; the stale hand-off note `docs/WHERE_I_STOPPED.md` is removed. No FermentIQ left, no leftover APK QR on the web page, no debug prints, no TODOs and no commented-out code in app code (checked by search).
5. **Scientific correctness:** checked by tests, which pass (substrate falls, biomass and product rise, Yp/s between 0 and 1, spec >= 90 %, with two documented exceptions: FERM-2026-003 is the one deliberately flagged batch and FERM-2026-001 drifts at the end on purpose so AFIE raises two real critical alerts).
6. **`docs/DEMO_CHECKLIST.md`** written (one page: order, logins, which batch for which point, what to say about limits).

## Test numbers (all from real runs)
| Suite | Result |
|---|---|
| Backend pytest (local) | 562 passed, 0 failed |
| Flutter `flutter test` (local) | 146 passed; `flutter analyze` no issues |
| Selenium Python suite (local, final code) | 701 passed, 0 failed, 2 skipped (703) |
| Login suite `login-tests.js` (local, final code) | 468 of 468 passed |
| Android E2E on `b77980a` (CI, full) | 395 passed, 0 failed, 3 skipped of 398, gate PASS |
| Android E2E on `main` `f6cc9f4` (CI) | 395 passed, 0 failed, 3 skipped, 1 rerun, gate PASS |
| Android E2E on `main` `e65c556` (CI) | 394 passed, **1 failed** (`test_ai_high_risk`, timeout), 3 skipped, gate PASS |
| Android E2E on `main` `c754b32` (CI, fresh full run) | 395 passed, 0 failed, 3 skipped of 398, gate PASS |
| Web CI/CD against the live site, `f6cc9f4` | 699 passed, **3 failed**, 6 reruns (gate PASS: no critical failures); the 3 failures are item 3 above |
| Web CI/CD against the live site, `cee29b7` (final) | 703 passed, 0 failed, 2 reruns |
| Security Review, Load Test (k6) | green on `b77980a`; Security Review green on later commits as listed in the Actions tab |

## Still open (not done, or I could not verify)
* **Live data:** Check0908 and the SCE-001 sample are still there until you run `scripts/live_fixups.py --apply`; the live QC user's department may still read "Quality Assurance" (change in Settings); the live batch count (6 or 7) was not read by me.
* **Render deploy log** not seen (no access).
* **The Kotlin app (`app/`)** was not reviewed beyond its CI suite; it is the first version and was not adapted to the lifecycle (stated in the README).
* **Not reviewed in depth:** a line-by-line palette check of every colour, every empty/offline state by eye (they are covered by existing tests, which pass), the PDF report text (only its glyphs were fixed earlier), and manual probing of the permission gates beyond the automated role tests (the login suite has about 470 role checks and passes).
* **ML external check** was not re-run on the new demo set (the model card says so).
* The failed Pages attempt and the three live-run failures remain visible in the Actions history; I did not delete any run.

## Decisions I made for you (safer option each time)
* Published a **new release v1.1.0** instead of replacing the v1.0.0 asset, so the old Kotlin APK stays available under its own tag; "latest" points to the new one.
* Treated Check0908 deletion as a **script you run** (dry run first), not something I do to live data.
* Left SCE-001 alone: it is yours. Recommendation: keep it only if you want a batch with real data to show; the demo works with six.

---

# Morning summary (night of 20 Dec 2026, branch `polish`)

## Freeze round (five fixes, nothing new added). Branch `polish` only, nothing merged.

1. **QC only, no QA.** Every place "QA" was used: seed department of the QC user "Quality Assurance" (now "Quality Control", `seed_demo.py`); Flutter test fixture certificate issuer "QA dept" (now "QC dept"; this is the one you saw in my screenshot: it came from my test fixtures, not the live site); backend test inputs (issuer "QA", department "QA", bio "QA Reviewer") and the security catalogue full name "QA Analyst" (now QC); documents that said "QA" meaning the college's evaluation briefs, not a department (`PROGRESS.md` title, `README.md`, `docs/APPLICABILITY.md`, `docs/MASTER_PROMPT.md`), reworded so the letters QA no longer appear. The app screens never had a QA department.
   **The live database may still say "Quality Assurance" for the QC user:** the seed only creates that account once, so change it in Settings (Department) on the live site.
2. **Counts agree.** The "12 / Active 4 / Completed 6 / B-100" numbers were from my screenshot harness (a fake backend with test batches B-100, B-200, B-300 plus nine fixtures), never the live site. I rebuilt the screenshots from a real backend seeded on an empty scratch database: batch list 6, Home "Total batches" 6, Active 1, Completed 1, tasks "View all 7 tasks" (5 shown), all from the same non-reference query. The twelve are not a thing on the server: nothing extra exists, so nothing was done with them. B-100 is a test fixture only. The 14 `GOLD-*` reference runs stay hidden from every count.
   **Live site:** it will read 6 plus your own SCE-001 (7). SCE-001 is **not one of the six**; it is an extra Running batch. `Check0908` is deleted by `python scripts/live_fixups.py --apply` (dry run first; exact code, one match only). I did not touch live data.
3. **"What I may do" removed** from Settings for every role in the Flutter app and the web app (the Permissions chip section is gone too). Tests now assert it is absent.
4. **Signature bar.** A stored signature is shown only if it is a real PNG of signature size; a blank or 1-pixel image shows nothing (the "Verified by" line stays). A proper signature still renders. New test for the tiny case.
5. **FERM-2026-001 is clean** (Yp/s 0.41, 80.2 % of theoretical, no warning). The one deliberate quality flag is **FERM-2026-003** (Completed, Citric Acid Bioreactor 03): its product is recorded 1.7x too high, so Yp/s 1.19 is above the theoretical 1.07 and the Overview shows "check the data". Test `test_headline_demo_batch_is_clean_and_exactly_one_batch_is_flagged` pins both. The "Biomass looks too low" text was a fixture line in my Flutter test backend only.
**Not done / still needed:** a new full Android E2E run on the final commit (the 395-passed run was on an earlier commit). Live fixes (delete Check0908 and the SCE-001 sample, QC department text) wait for you.

### Two more fixes before the merge
* **The 18 alerts.** They were not genuine. 14 sat on the hidden reference runs (`GOLD-*`) and 4 on demo batches: 3 identical "DO exceeds 90 %" rows (one each on the completed, downstream and released batches) and 1 "temperature deviates" row on the Planned batch FERM-2026-005, which has no readings. All 18 came from an old one-shot rule (`evaluate_telemetry`) that `seed_demo` ran on each batch's last stored values and wrote as plain rows, so **AFIE Layer 1 (de-duplication and hysteresis) never saw them**: the engine itself was fine and is covered by its own tests. `seed_demo` now writes no hand-made alerts: it runs the real Layer 1 over the seeded readings. Result: **2 alerts, both on the running batch FERM-2026-001, both Critical**: temperature above range (33.2 C against a 30.0 setpoint, 6 occurrences folded into one alert) and pH below range (3.90 against 5.0, 4 occurrences folded into one). That is the talking point: many out-of-range readings, one open alert per variable. To make this visible the batch drifts in its last 4 hours, so its time in spec is about 81 % (the other three data batches stay at 90 % or more). Home and the Alerts badge now read 2.
* **Phase label.** The Overview line is detected from the biomass samples; the text under it was a hand-written seed note ("Steady exponential growth phase") that contradicted it. The note is now neutral ("Pilot run with online readings every 30 minutes and lab samples every 2 hours"). FERM-2026-001 shows Stationary (biomass has levelled off at 17 g/L while ethanol is still being made). The same problem for every batch: FERM-2026-003, -009, -010 now show the phase they ended in (Stationary) instead of the words "completed/downstream/released"; the Planned and Prepared batches (FERM-2026-005, -008) show no phase line at all. Flutter now writes "Stationary" instead of the raw lowercase word.


---

## Latest round (your two newest messages: the review list, and "cut the demo down"). Branch `polish` only, nothing merged.

### Demo data: six batches, one per lifecycle stage
| Stage | Batch | Name | Organism |
|---|---|---|---|
| Planned | FERM-2026-005 | Recombinant Protein Pre-Culture | Pichia pastoris |
| Prepared | FERM-2026-008 | Yeast Seed Train, Stage 2 | Saccharomyces cerevisiae |
| Running | FERM-2026-001 | Ethanol Pilot Run A | Saccharomyces cerevisiae |
| Completed | FERM-2026-003 | Citric Acid Bioreactor 03 | Aspergillus niger |
| Downstream | FERM-2026-009 | Citric Acid Production Run 09 | Aspergillus niger |
| Released | FERM-2026-010 | Ethanol Production Run 10 | Saccharomyces cerevisiae |
* **Removed (deleted by `seed_demo` on the next deploy, with their readings, samples, alerts and upstream records):** FERM-2026-002 (E. coli insulin fed-batch, active), FERM-2026-004 (Lactobacillus, completed), FERM-2026-006 (Corynebacterium, paused), FERM-2026-007 (Bacillus, aborted). **Changed:** FERM-2026-008 was a Running batch; it is now Prepared and its readings and samples are cleared so it is consistent. Only these five exact codes are touched; a test proves a batch a person made is never deleted.
* **Recoverable?** Yes, two ways: your verified backup (dumpdata) has all of them, and they are deterministic seed data, so the old definitions are in git history (commit before `Demo set cut to six batches`). Nothing was deleted yet on the live site: that happens when Render deploys after you merge.
* **Golden reference runs (14 `GOLD-*` batches)** are not deleted: they are the data behind the envelope chart and the organism KPIs. They no longer appear in the batch list, Home or the dashboard total (`?include_reference=true` shows them; opening one by id and the analytics are unchanged). This is why the live list will read 6, not 26.
* **SCE-001** is your own live batch, not seed data, so a fresh deploy cannot create it. It is Running, so on the live site it is a **seventh** (it duplicates the Running slot). It is not touched. The live site also has `Check0908` ("Sync test", id 12), a test row of yours: `scripts/live_fixups.py --apply` deletes it. Both are live data, so I did not touch them.
* Science: a test (`test_seeded_runs_are_scientifically_sensible`) checks, for the four batches that have data, that substrate falls (never rises beyond 1 g/L of analytical noise), product and biomass rise, Yp/s is between 0 and 1, titre, productivity > 0 and time in spec is at least 90 %.
* **Home** shows the 5 most urgent tasks (alerts, live runs, release blockers, downstream, QC, completing, starting, preparing) and "View all N tasks" opens the full list, in both apps, whatever the number of batches.

### The review list (items 1 to 13)
1. **Digital ID badge removed** (card, QR and its empty state, code and CSS) in both apps. The employee ID stays in the account header ("Employee ID FRV-0001" or "No employee ID yet") and in Users and employees (Admin). Tests changed to assert it is gone and the ID is shown. The unused `qr_flutter` package is still listed in `pubspec.yaml` (harmless; remove with `flutter pub remove qr_flutter` when you have a network).
2. **"Dissolved O2" tile**: the font (Poppins) has no subscript 2. The label is now "Dissolved oxygen" in both apps.
3. **Downstream "In 1000 g, out 950 g"**: no arrow (the font has none). Same on web.
4. **The solid square under "Verified by Q. Analyst"** was the verifier's saved signature image. In my test data that signature is a 1-pixel PNG stretched into the box, which is what the square was; a real signature is the drawn strokes on a white card. Nothing was broken in the app, but the card now has a border and a broken image shows nothing instead of a block. I cannot show a real signature without drawing one on your phone.
5. **Stepper**: on a narrow card the six steps go in two rows of three (still in order) at a readable 11.5 px; one row on wide screens. Tested at 320x568, 360x740 and landscape: no label shrinks, overlaps or leaves the card.
6. **Settings sections, the facts:** *Alert thresholds* were never a separate screen: they are the temperature, pH and DO limits inside **Organism presets** (permission `alert.thresholds`, or `organism.manage`): merged, not dropped. *Sample defaults* never existed anywhere in the project (git history only has my own notes about it). I put them back as real, separate Settings sections in both apps: **Organism presets** (everything, `organism.manage`), **Alert thresholds** (the five limits, `alert.thresholds` or `organism.manage`) and **Sample defaults** (the OD600-to-biomass factor `gdcw_per_od`, the only sample-related default the backend has, `organism.manage`). They edit the same organism records. The Flutter app had no organism editor at all; it now has one.
7. **Web Overview rebuilt** like the phone app: stepper, a status-coloured header card (name, status, organism, phase, substrate and notes), six tiles with icons and colour by value (temperature, pH, dissolved oxygen, volume, biomass, product), "Yield and quality" (KPI cards, check-data banner, note) and Open alerts. The yield cards and alerts moved here from the Samples section, as on the phone.
8. **Digital signature box**: dark surface, visible teal border, a "Draw your signature here" hint with an icon, a baseline; ink shows light on dark. The saved PNG is still dark ink on transparent, so it reads on the white PDF. Same in both apps.
9. **Desktop**: from 900 px wide there is a left side navigation (Home, Batches, Alerts, Settings with the alert badge) and the content uses the rest of the width (the six tiles sit in one row). Phones and landscape phones keep the bottom navigation. Checked at 1280 and 1440 by tests (navigation at the left edge, full height, stacked; no horizontal scroll).
10. **Upstream checklist**: drawn boxes (teal with a tick when done), not text glyphs.
11. **Phone numbers**: seed accounts now have +91 98765 43201 to 43204 (obviously fake). `replace_user_identity` uses the same range. Test inputs typed by tests are unchanged.
12. **Glyph sweep**: the font has no ₂ → ← Δ ✓ ☐ ☑ ☾ ☀ ★ ⚠ ✖ ✔ ↓ λ α. Every one was removed or redrawn (theme toggle is now a drawn sun/moon, stepper tick is drawn, "Mean |ΔT|" became "Mean temp. deviation", µ uses the micro sign the font has). Guard tests fail if one comes back: Selenium (web source, phone source, PDF source) and Flutter (`polish_test.dart`). **PDF:** the report code had "≥", "µ", "→" and "←" the base PDF fonts cannot draw; they now read "at least", "µ", and words. I checked the PDF by source and by the existing report tests, **not by rendering and looking at a PDF**: please open one report to confirm.
13. **Web vs phone, screen by screen:** I fixed what I found: Overview, the signature box, the desktop layout, the checklist, the theme toggle, Home (task cap and order), Settings (three sections). I did **not** do a full screen-by-screen audit of every screen in both apps; what is not covered is listed here honestly: the web Alerts, Batches list and Analysis pages and the phone's equivalents were not compared line by line.

### Tests run tonight on this branch (real runs)
| Suite | Result |
|---|---|
| Backend pytest | **560 passed**, 0 failed |
| Login suite | **468 of 468 passed** |
| Selenium Python | **700 passed**, 2 skipped (HTTPS-only), 1 passed on automatic rerun |
| Flutter `flutter test` | **144 passed**; `flutter analyze` no issues |
| Android E2E (Kotlin app, full, CI run 50801956892 on the new six-batch seed) | **393 passed, 4 failed, 3 skipped of 400** (gate PASS: the 4 were not critical). The 4 failures were the data-driven cases `TC_CRUD_027/029/031/032` that open the retired batches 002, 004, 006 and 007 by code. Fixed by pointing the list at the six demo batches (so the matrix now has 6 such rows instead of 8: the two extra rows existed only for batches that no longer exist). Re-run of those six rows in CI (run 50806859322): **6 of 6 passed**. **Then a clean full run on polish (run 50815221084, commit 5c630de): 395 passed, 0 failed, 3 skipped of 398, all 8 shards and the gate green.** 398, not 400, because the two matrix rows for the retired batches no longer exist. |
Tests changed (not deleted): seed counts 24 to 20 in the DB and 6 in lists; the Home test now looks in "View all"; the profile and badge tests now assert the badge is absent and the ID is shown; Overview/KPI tests follow the KPI move; the "most urgent first" ordering test replaced an order assertion. New tests: Selenium `test_14_wide_overview_settings.py` (25), Flutter `polish_test.dart` (9) and Home cap tests, backend tests for the six-batch set, the retirement, the list filter and the science checks.

### Screenshots
Phone app (`shots/polish/flutter2/`): `home.png`, `home_view_all.png`, `batches.png`, `overview.png`, `overview_lower.png`, `overview_320.png` (stepper at 320), `samples.png`, `downstream.png`, `settings_top.png`, `signature_pad_empty.png`, `signature_pad_signed.png`. Web (`shots/polish/web2/`): `home_390/1440`, `batches_390/1440`, `overview_320/390/1280/1440`, `samples_390`, `downstream_390`, `process_checklist_390`, `settings_*`. The Flutter shots use test data (the harness user is the engineer), not your phone; the web shots include three extra test batches the harness created.

### Decisions for you
* Merge, then Render deploy deletes the four retired demo batches on the live site (recoverable from backup). Say if you would rather keep any.
* `scripts/live_fixups.py --apply` deletes `Check0908` (dry run first).
* The Kotlin app (`app/`) was not touched by this round: it still has its own Home and batch list; the full Appium suite ran against the new seed in CI: 393 passed, 4 failed because they named retired batches (fixed; a clean full run followed: 395 passed, 0 failed).

Everything below is on the `polish` branch only. Nothing was pushed to `main`, nothing merged, no live data changed, the live negative-login suite was not run, the phone was not touched.

## What I did (all committed and pushed to `polish`)
1. **The four queued items.**
   * SCE-001 sample (t = 24 h, substrate 32 g/L, product 23 g/L): it is **live data, so I did not change it**. Decision: delete it, not invent a value (the substrate cannot rise from 0.2 to 32 g/L in a batch run; 23 g/L product from 20 g/L substrate is impossible). Proven on a scratch copy of the pre-lifecycle backup: before, Yp/s and Yx/s were empty ("check data"); after deleting that row, titre 8.9 g/L, Yp/s 0.449, Yx/s 0.164. Added a read-only check, `python manage.py audit_samples [BATCH-CODE]`, with tests; on the backup it flags SCE-001 (sample 7005) and nothing else.
   * README and docs describe the lifecycle, the three clients, the Analysis tab, the ML model and real test numbers; no FermentIQ (also removed from the API schema title, settings, `.env.example` and the older docs), no old APK QR in the README or release docs; `docs/qr/ferovia-apk-qr.png` and `scripts/make_qr.py` still exist (see decisions).
   * `docs/SCIENCE.md` has a References section: Monod 1949, Luedeking-Piret 1959, Rosso et al. 1993, Pirt 1965, each with title, journal, year and DOI where one exists. Not cited, and said so in the file: the preset parameter values, the theoretical yields, the Runge-Kutta method, the AFIE alert bands.
   * Seed/demo data: already clean (`@ferovia.local`, `+1 555 010 010x`). The only real personal address is **user #6 in the live database** (a Gmail account with phone and name). I did not touch it.
2. **Repo cleanup**: removed the unused Flutter `TwinScreen`, `scripts/vector_to_svg.py`, two empty placeholder folders. Unsure, left alone, listed under decisions.
3. **Code-review sweep**: no TODO/FIXME, no commented-out code, no debug prints in app code. Long functions listed under "still left".
4. **Parity**: `docs/FEATURE_PARITY.md` (table both ways). No gap was small enough to fix safely.
5. **Tests added**: `batches/test_validation_edges.py` (15), `batches/test_data_checks.py` (3), 3 more ML endpoint tests. Coverage of the lifecycle/downstream/upstream/ML modules was 96 % in a real run (214 tests in `batches` and `intelligence`; uncovered lines are error branches).
6. **Flutter**: `test/settings_account_test.dart` (7 tests: My account blocks, permission list, sign-out, About, Users/Roles pages, splash).
7. **ML model card**: re-ran the whole evaluation (fresh, 6,000 simulated batches, nothing saved, served model untouched) and added a dated table next to the v1.0 numbers. Conclusions unchanged: hold-out R² 0.94 (titre) / 0.97 (Yp/s) on simulated data; negative R² on unseen organisms and on the app's own demo batches; not for release decisions.
8. `docs/CODE_MAP.md` updated; 9. `docs/VIVA_PREP.md` written.

## Update after your second set of instructions (polish branch only; nothing pushed to main)

### Your decisions 1 to 6
1. **SCE-001 sample and user #6 (live data): prepared, NOT applied.** I have no live credentials and you are not writing passwords to disk, so I could not and did not change live data. Two tools are ready, both tested on a scratch copy of your verified backup:
   * `python scripts/live_fixups.py` (dry run) then `--apply`: finds the one impossible sample of SCE-001 (t = 24 h, substrate 32 g/L from a 20 g/L start), refuses to continue unless it is exactly one, deletes it, and prints the KPIs. Tested result on the backup copy: before titre 23.0, Yp/s and Yx/s empty ("check data"); after: titre 8.9, Yp/s 0.449, Yx/s 0.164, productivity 0.89, duration 10 h, 7 samples left. Needs `FEROVIA_ADMIN_PASSWORD` set in your own shell.
   * `python manage.py replace_user_identity 6 --email user6@ferovia.local --name "Demo User Six"` (dry run), then add `--apply`: swaps the real e-mail, name and phone of that one account for fictional ones (`+1 555 010 0106`), changes nothing else, refuses non-fictional values. It needs `DATABASE_URL` in your shell (the admin API cannot change an e-mail address). It has 5 tests. The repo and the seed contain no real personal data (checked again).
   * Order for the morning: live backup copy already exists, run the dry run, run `--apply`, open Batches, SCE-001, confirm the Yield cells show numbers.
2. **APK QR removed** from the web login page (and `web/img` and `docs/qr` PNGs, and the APK entry of `scripts/make_qr.py`). Correction: I earlier said Selenium tests depended on that QR; none did. New assertions: Selenium `test_login_page_offers_no_apk_download` (no install text, no `.apk`, no QR image or caption) and `test_login_page_still_shows_the_source_code_qr`; the login suite checks the two QR ids are absent.
3. **Kotlin-era docs labelled**: a banner "Earlier version ... current phone app is Flutter" on `docs/APPIUM_FAILURE_ANALYSIS.md`, `REQUIREMENTS_COVERAGE.md`, `PHONE_INSTALL.md`, `RELEASE.md`, `MASTER_PROMPT.md`, `SCIENTIFIC_SPEC.md`, `APPLICABILITY.md`, `WHERE_I_STOPPED.md`, a header in `scripts/build_apk.ps1`, and new `app/README.md` and `appium-tests/README.md`.
4. **Kotlin app kept.** TC_PROF_010 / TC_PROF_011: **a genuine bug in the Kotlin app, found with CI evidence.** The app is edge-to-edge, so Android no longer resizes it for the keyboard; the open keyboard covered the confirm-password field, the Appium tap landed on a keyboard key, and that character was typed into the new-password field (15 characters instead of 14, so "New passwords do not match"). Proof: three CI runs with extra diagnostics (field lengths after each action): the length of the new-password field went 14 to 15 exactly at the click on the confirm field. Fix: `imePadding()` on the Profile screen column (a real fix for real users, not a test change). After the fix a CI run of 7 targeted tests passed 7 of 7 (run 50664867243).
5. **The three flaky tests**: cause found and fixed, no skips, no blind retries.
   * TC_NOTIF_012 and TC_REG_P0_008: the app learns about new server alerts by asking for a sync token every 5 seconds, so the badge trails the server on a busy CI emulator (failure showed badge 20 against server 25). TC_NOTIF_012 also wrongly assumed one evaluation creates exactly one alert (it created 6). They now wait (up to 40 s, re-reading both numbers each second) until the badge equals the server's unread count, and fail with both numbers if it never does; TC_NOTIF_012 now asserts the server count rose and the badge caught up.
   * TC_TWIN_013: a Compose field was recomposed between finding it and reading it (`StaleElementReferenceException` in the typing read-back); the read now goes through `text()` which re-finds the element.
   * Evidence: the 7 targeted tests passed 7 of 7 in run 50664867243. A full 400-test Android run on `polish` was started at the end (run 50667797390): its result is at the bottom of this file if it finished.

### A. Brand screenshot problems
1. **Empty-square icons: an artefact of my render harness, not real.** `flutter test` renders with a placeholder font unless the icon font is loaded; my screenshot harness loaded Poppins but not `MaterialIcons`. Evidence in `shots/polish/`: `A1_without_icon_font_settings.png` (squares) against `A1_with_icon_font_settings_top.png` (same screen, same code, icon font loaded: real icons). The web app's screenshots (`shots/polish/web/`) show real icons (it uses text glyphs and SVG). I could not capture a physical-phone screenshot (not touching your phone), so for a real device the evidence is the font being a standard Flutter asset plus the harness proof. If you want certainty, look at the phone after you install a new build.
2. **ID badge**: with no employee ID the placeholder is now a theme-coloured box with a muted QR glyph (no white square). With an ID it stays dark on white, which a QR code needs to be scannable. Test added.
3. **"Connecting..." chip**: two real bugs. The first check ran only after 5 seconds, and a server that answered the sync call with an error status (for example 404) never moved the chip off "Connecting". Now the first check is immediate, an answer with an error status counts as connected, and no answer at all (timeout or no network, which the client reports without a status) shows "Offline" (it used to stay as it was). Screenshots: `A3_chip_connected_home.png` ("Synced just now", green) and `A3_chip_offline_home.png` ("Offline", amber). 3 tests.
4. **Seeded demo users** now have realistic names: Anika Rao (Admin), Daniel Okafor (Process Operator), Sofia Martins (QC Analyst), Tomas Weber (Process Engineer). The role-based `@ferovia.local` login addresses (`admin@`, `operator@`, `qc@`, `engineer@`) are unchanged on purpose: renaming them would create new accounts on the live site on the next deploy and break the live Selenium run, the load tests and CI. The Flutter test data no longer uses "Eng Ineer" or example.com. The web app shows whatever the server sends, so it shows the new names (`shots/polish/web/A5_settings_scrolled_down.png`). The names will appear on the live site after the next deploy (seed_demo runs on deploy and renames the existing accounts in place).
5. **Settings scrolled down**: `shots/polish/A5_settings_scrolled_down.png` (Flutter) and `shots/polish/web/A5_settings_scrolled_down.png`. Honest gap: the Flutter Settings has My account, Users and employees, Roles and permissions, About. **Organism presets exists only in the web app; "Alert thresholds" and "Sample defaults" do not exist in either app** (no backend for them), so they are not on screen and I did not fake them. Decision for you: build them, or drop them from the brand brief.

### B. Four-tab batch page (Flutter and web, same structure)
* Tabs: **Overview** (status, stepper, setpoints, KPIs, summary, lifecycle buttons, as before), **Process** (1 Upstream preparation, 2 Readings, 3 Samples, one scrolling page, each section with a numbered header saying where it sits in the run, a state chip such as "Checklist complete" or "No readings yet", and its own empty state; a jump bar with "1 Upstream, 2 Readings, 3 Samples" stays at the top while you scroll), **Analysis** (simulator, AFIE, ML prediction; same permission as before), **Downstream** (downstream steps, final QC and release, then "Report and traceability").
* No feature removed. Permissions unchanged: the old Report tab was shown only with `report.generate`; its content (PDF download and traceability) is now a section of Downstream with the same condition. Analysis still needs `simulator.run` or `ai.recommend`.
* Tabs scale to fit; no sideways scroll at 320x568, 360x740 or landscape (Flutter overflow tests run all four tabs at 320x568, 360x740, 740x360 and 568x320; Selenium checks the web page and tab row at 320x568, 360x740 and 740x360).
* Tests: every test that named an old tab was changed, none deleted. New: Flutter `batch_tabs_test.dart` (8 tests: four tabs and no old ones, permissions, no sideways scroll at 320 px, section order, jump, empty states, Downstream report permission both ways), Selenium `test_13_batch_tabs.py` (15 tests), login suite "Batch page: four tabs in time order" (3 per role).
* Screenshots of all four tabs: Flutter `shots/polish/B_tab1_overview.png`, `B_tab2_process_top.png`, `B_tab2_process_readings.png`, `B_tab2_process_samples.png`, `B_tab3_analysis.png`, `B_tab4_downstream.png`, `B_tab4_downstream_report_trace.png`, and `B_320x568_process.png`, `B_landscape_process.png`; web in `shots/polish/web/` (same names plus `B_desktop_process.png`). (`shots/` is not committed.)
* Small change you did not ask for: the text "Record these on the Upstream tab" now says "Upstream preparation section of the Process tab".

## Test numbers (real runs, after all of the above, on `polish`)
| Suite | Result |
|---|---|
| Backend pytest | **557 passed**, 0 failed |
| Login suite (`login-tests.js`) | **468 of 468 passed** |
| Selenium Python suite | **675 passed, 2 skipped** (HTTPS-only checks), 1 passed on automatic rerun (flaky, not hidden) |
| Flutter `flutter test` | **132 passed**; `flutter analyze` no issues |
| Android E2E, 7 targeted tests (PROF_006/007/010/011, NOTIF_012, REG_P0_008, TWIN_013) | **7 of 7 passed** (run 50664867243) |
| Appium smoke on a local emulator | not run (no emulator, your phone untouched) |
Earlier same-night numbers (before the second instructions) are in the git history of this file.

## Still red or open
* Nothing known red in the suites above. Full Android E2E on `polish`: see the last line of this file.
* Live data fixes (SCE-001 sample, user #6) wait for you.
* Flutter lacks Organism presets, the envelope chart, filters, batch CSV import (`docs/FEATURE_PARITY.md`, table now shows tabs as equal); Alert thresholds and Sample defaults do not exist anywhere.
* Kotlin app: not adapted to the lifecycle gates (unchanged), no longer has the change-password bug.
* Long functions and the 1,700-line `web/app.js` are still unrefactored.

## Full Android E2E on `polish` (run 50667797390, after the last code change)
**397 passed, 0 failed, 3 skipped of 400, gate PASS.** The 3 skips are the documented ones (A11Y_026, UPLD_006, UPLD_007). This is the first full run in which none of the cases that failed before (PROF_010, PROF_011, NOTIF_012, REG_P0_008, TWIN_013) failed. One run is evidence, not proof, for the three flaky ones: if one of them fails again, the failure message now names the badge and server numbers.
