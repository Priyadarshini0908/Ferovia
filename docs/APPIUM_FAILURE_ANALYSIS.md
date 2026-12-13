# Appium failure analysis: Android E2E run #29

Run: https://github.com/Priyadarshini0908/Ferovia/actions/runs/49133723785 (commit `cbca7c6`)

400 tests: 385 executed, **187 passed, 198 failed**, 3 skipped, 12 not executed. Nothing was fixed; this is analysis only.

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

What is known: the scroll step (`scroll_to` in `automation/pages/base_page.py`, a UiScrollable search) returns "not found" in the Appium log in several cases, and its error is ignored, so the test then waits 15 s and fails.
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

The `api` fixture logs in once per session (`automation/tests/conftest.py`); the access token lifetime is 30 minutes (`JWT_ACCESS_MINUTES`).

## 5. Collapsed profile forms (12)

Example: `TC_PROF_006` "Change password: mismatch rejected" waits for `profile_old_password_input`.

`ProfileScreen.kt` keeps both forms closed by default. They open with `profile_edit_toggle_btn` and `profile_password_toggle_btn`, which the tests never tap.

## Not diagnosed (8)

`TC_AUTH_022`, `TC_AFIE_023`, `TC_DASH_010` to `TC_DASH_013`, `TC_SRCH_022`, `TC_NOTIF_012`.

## Also not in the 198

12 tests never ran: shards 1, 3 and 4 ran close to the 35-minute limit and did not finish their tests.
