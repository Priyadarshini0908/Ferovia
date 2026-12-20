# Morning summary (night of 20 Dec 2026, branch `polish`)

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
