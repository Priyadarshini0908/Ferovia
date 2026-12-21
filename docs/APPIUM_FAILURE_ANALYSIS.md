> **Earlier version.** This page describes the first, native Kotlin (Android) version of Ferovia, kept for reference and because its Appium suite is still part of the project. The current phone app is the Flutter app (`flutter_app/`) and there is also a web app; see the README and `docs/CODE_MAP.md`. Nothing here is distributed as an APK.

# Appium failure analysis: Android E2E run #29

Run: https://github.com/Priyadarshini0908/Ferovia/actions/runs/49133723785 (commit `cbca7c6`)

400 tests: 385 executed, **187 passed, 198 failed**, 3 skipped, 12 not executed. This page analyses run #29 as it was before any fix. What changed afterwards is in the last section.

## Top 5 causes

| # | Cause | Failures | Confidence | Fix would be in |
|---|---|---|---|---|
| 1 | Element is not on the screen when the test waits for it | 109 | Symptom confirmed, underlying reason **not** confirmed | tests (probably) |
| 2 | Test reads the text of a container that has no text of its own | 39 | Confirmed for the error banner and KPI cards, inferred for the rest | app or tests |
| 3 | Dropdown options are in a popup that does not expose test IDs | 16 | Confirmed in code and screenshot | app |
| 4 | The tests' API login expires after 30 minutes | 14 | Confirmed by timing | tests / CI settings |
| 5 | Profile forms are collapsed and the tests never open them | 12 | Confirmed in code and screenshot | tests |

The remaining 8 failures are not diagnosed. 109 + 39 + 16 + 14 + 12 + 8 = 198.

## 1. Element not on screen (109)

By screen: batch form 40, simulator 34, batch list/detail 20, other screens 15.
Most frequent: `twin_run_btn` (29), `batches_title_text` (9), `batch_form_error_banner` (9), `batch_form_volume_input` (8).

Example: `TC_A11Y_014` "Touch target >=48dp: twin_run_btn". The screenshot shows the top of the simulator page; the Run button is further down.

What is known: the scroll step (`scroll_to` in `appium-tests/pages/base_page.py`, a UiScrollable search) returns "not found" in the Appium log in several cases, and its error is ignored, so the test then waits 15 s and fails.
Other screenshots show the on-screen keyboard covering a field, or the form scrolled past the error banner at its top.
This group is probably more than one problem. Check `batches_title_text` separately: in `TC_CRUD_003` the app is still on the batch form after the test expected the list.

## 2. Reading text from a container (39)

Assertions such as `'valid email' in ''` or `'22' in ['null']`.

Example: `TC_AUTH_004` "Empty email rejected". The screenshot shows "Please enter a valid email address.", but the test read an empty string: the ID is on the banner row, the text is on a child.
The KPI cards are the same: `TC_DASH_007` reads `null` while the card shows 22.

Also in this group by the same pattern (not individually checked): role badges, AFIE validation messages, alert badge count and severity chips.

## 3. Dropdown popups (16)

Example: `TC_FILT_003` "Status filter 'active' matches backend count". The menu is open on screen with "Active" visible, but `batches_status_dropdown_option_active_btn` is not found.

`testTagsAsResourceId` is set only at the root in `MainActivity.kt`. A `DropdownMenu` is a separate window and does not inherit it (`FeatureComponents.kt`, `FeroviaDropdown`). The account dialogs already work around this with `dialogTag`.

## 4. Expired API token (14)

`401 Client Error` from `http://127.0.0.1:8000/api/batches/...`. Every one of these started after minute 30 of its shard.

Example: `TC_SRCH_013` "Clearing the search restores the full list".

The `api` fixture logs in once per session (`appium-tests/tests/conftest.py`); the access token lifetime is 30 minutes (`JWT_ACCESS_MINUTES`).

## 5. Collapsed profile forms (12)

Example: `TC_PROF_006` "Change password: mismatch rejected" waits for `profile_old_password_input`.

`ProfileScreen.kt` keeps both forms closed by default. They open with `profile_edit_toggle_btn` and `profile_password_toggle_btn`, which the tests never tap.

## Not diagnosed (8)

`TC_AUTH_022`, `TC_AFIE_023`, `TC_DASH_010` to `TC_DASH_013`, `TC_SRCH_022`, `TC_NOTIF_012`.

## Also not in the 198

12 tests never ran: shards 1, 3 and 4 ran close to the 35-minute limit and did not finish their tests.

## Follow-up: run #30 (commit `a78ee20`)

Run: https://github.com/Priyadarshini0908/Ferovia/actions/runs/49140323631

| Run | Total | Passed | Failed | Skipped | Not executed | Pass % |
|---|---|---|---|---|---|---|
| #29 (`cbca7c6`) | 400 | 187 | 198 | 3 | 12 | 48.57 |
| #30 (`a78ee20`) | 400 | 257 | 140 | 3 | 0 | 64.74 |

The release gate still **fails** in #30 (33 of 107 critical cases failed). Against #29: 68 failed cases now pass, 9 not-executed cases now pass, and **7 cases that passed before now fail**.

### The 140 failures by cause

| Cause | Failures | Example | Confidence | Status |
|---|---|---|---|---|
| A. The scroll helper gave up after one swipe | 117 | TC_TWIN_003 | Confirmed in the Appium log (shard 1: all 283 scroll gestures returned "no more to scroll"); that it explains every case here is inferred | Fixed in the tests |
| C. The open filter panel leaves the batch list no room, so no rows exist | 8 | TC_FILT_019 (`assert 0 == 16`) | Confirmed in code and screenshot | Fixed in the tests (close the panel first) |
| F. The alert badge number is not exposed to UiAutomator | 4 | TC_NOTIF_007 (`assert 0 == 24`) | Inferred: the badge is on screen, and Material 3's navigation item clears the icon's semantics | **Not fixed** (needs more than a testTag in the app) |
| B. A lazy list only contains the rows on screen | 3 | TC_SRCH_022 | Confirmed in code and screenshot | Fixed in the tests (scroll and collect) |
| D. Tests expected the old KPI card labels | 3 | TC_DASH_004 | Confirmed | Fixed in the tests |
| G. Offline, the dashboard shows saved data instead of an error banner | 2 | TC_OFF_001 | Confirmed in the screenshot | **Not fixed**: the app behaves as designed or the test does; needs a decision |
| H. Not diagnosed | 2 | TC_VAL_029 | - | **Not fixed** |
| E. Android reports `password=true` even while the text is shown | 1 | TC_AUTH_022 | Confirmed in the screenshot | Fixed in the tests (check the shown text) |

### The 7 regressions

TC_A11Y_018, TC_NAV_040, TC_PROF_012, TC_REG_P0_002, TC_REG_P0_003, TC_SESS_006, TC_UPLD_004. All are in cause A, and they were **introduced by the run #29 fix**: that change replaced the old UiScrollable search with a swipe loop that trusted the gesture's return value.

### Verified before pushing, and not

All 400 tests collect and the report self-test passes. The new scroll and list code was checked against a fake screen only. **None of these fixes has run on an emulator yet**; the next Android E2E run is their first real test. The pytest time budget per shard was raised from 45 to 55 minutes because full-page scrolling takes longer. No test was removed or skipped, and the release gate is unchanged.

One finding is an app usability issue rather than a test issue: with the filter panel open on a phone-sized screen, no results are visible (cause C).

## Follow-up: the run on `7aa60bc` (first run with the fixes above)

Run: https://github.com/Priyadarshini0908/Ferovia/actions/runs/49146741177

400 tests: **347 passed, 50 failed**, 3 skipped, 0 not executed (87.41%). 90 cases that failed in run #30 now pass and none that passed now fails. The gate still **fails**: 12 of 107 critical cases failed.

| Cause of the 50 | Failures | Fix |
|---|---|---|
| **App bug:** creating a batch with the substrate name left blank is rejected by the server (the web app had the same bug) | about 22 | App and web now leave the field out; the server stores its default, "Glucose" |
| **App bug:** rotating the phone returned the user to the Dashboard | 5 | Navigation now waits for the saved session |
| Tests compared the simulator against the old `v1` endpoint; the app and web use `v2` | 5 | Test uses `v2` |
| Alert badge number hidden from accessibility | 4 | The Alerts tab now has the description "Alerts, N unread" |
| Swipes starting on a fixed header did not move the list; lists swiped further than their height | about 4 | Second swipe pass inside the list; half-height steps |
| Expected old wording for the derived titre field | 2 | Updated |
| Offline, the dashboard shows saved data instead of an error banner | 2 | **Not fixed**: needs a decision |
| Others (lost tap on Cancel, clipped button measurement, timing that included scrolling, three not diagnosed) | about 6 | Partly fixed in the tests |

The "about" counts are inferred from the failing step; the next run is the check.

