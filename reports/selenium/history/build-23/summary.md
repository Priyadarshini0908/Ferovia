# Selenium test summary (build #23, commit 06c3a36)

Target: https://priyadarshini0908.github.io/Ferovia/ · Deployment: OK: live app.js matches web/app.js

| Metric | Value |
|---|---|
| Total test cases | 703 |
| Executed | 703 |
| Passed | 700 |
| Failed | 3 |
| Skipped / Not executed | 0 |
| Pass rate (of executed) | 99.57% |
| Critical failed | 0 of 152 (0.0%) |
| Retried once | 0 |

## By category
| Category | Passed | Failed | Skipped |
|---|---|---|---|
| Analysis Path | 13 | 0 | 0 |
| Api Rbac | 85 | 0 | 0 |
| Auth Ui | 37 | 0 | 0 |
| Batch Crud Forms | 36 | 0 | 0 |
| Batch Tabs | 13 | 3 | 0 |
| Deploy Smoke | 28 | 0 | 0 |
| Lifecycle Ui | 19 | 0 | 0 |
| Rbac Ui | 79 | 0 | 0 |
| Responsive Simulator | 42 | 0 | 0 |
| Route Guard Nav | 83 | 0 | 0 |
| Samples Upload | 23 | 0 | 0 |
| Session Errors Regression | 41 | 0 | 0 |
| View Elements | 176 | 0 | 0 |
| Wide Overview Settings | 25 | 0 | 0 |

## Failed tests
- `test_the_four_tabs_and_the_process_page_do_not_overflow[305x568, a 320 screen with a classic scrollbar-305-568]` (Batch Tabs): AssertionError: the tab row scrolls sideways at 305x568, a 320 screen with a classic scrollbar: {'page': -11, 'tabs': 85}
assert 85 <= 1
- `test_the_four_tabs_and_the_process_page_do_not_overflow[320x568-320-568]` (Batch Tabs): AssertionError: the tab row scrolls sideways at 320x568: {'page': 0, 'tabs': 55}
assert 55 <= 1
- `test_the_four_tabs_and_the_process_page_do_not_overflow[360x740-360-740]` (Batch Tabs): AssertionError: the tab row scrolls sideways at 360x740: {'page': 0, 'tabs': 15}
assert 15 <= 1
