# Selenium test summary (build #22, commit f6cc9f4)

Target: https://priyadarshini0908.github.io/Ferovia/ · Deployment: OK: live app.js matches web/app.js

| Metric | Value |
|---|---|
| Total test cases | 702 |
| Executed | 702 |
| Passed | 699 |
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
| Batch Tabs | 13 | 2 | 0 |
| Deploy Smoke | 28 | 0 | 0 |
| Lifecycle Ui | 19 | 0 | 0 |
| Rbac Ui | 79 | 0 | 0 |
| Responsive Simulator | 42 | 0 | 0 |
| Route Guard Nav | 83 | 0 | 0 |
| Samples Upload | 23 | 0 | 0 |
| Session Errors Regression | 41 | 0 | 0 |
| View Elements | 176 | 0 | 0 |
| Wide Overview Settings | 24 | 1 | 0 |

## Failed tests
- `test_the_four_tabs_and_the_process_page_do_not_overflow[320x568-320-568]` (Batch Tabs): AssertionError: the tab row scrolls sideways at 320x568: {'page': -15, 'tabs': 70}
assert 70 <= 1
- `test_the_four_tabs_and_the_process_page_do_not_overflow[360x740-360-740]` (Batch Tabs): AssertionError: the tab row scrolls sideways at 360x740: {'page': 0, 'tabs': 15}
assert 15 <= 1
- `test_upstream_checklist_uses_drawn_boxes_not_font_glyphs` (Wide Overview Settings): assert (0 >= 5)
 +  where 0 = len([])
