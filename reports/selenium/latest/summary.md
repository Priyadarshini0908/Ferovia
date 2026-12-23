# Selenium test summary (build #30, commit 14ba2e1)

Target: https://priyadarshini0908.github.io/Ferovia/ · Deployment: OK: live app.js matches web/app.js

| Metric | Value |
|---|---|
| Total test cases | 737 |
| Executed | 737 |
| Passed | 736 |
| Failed | 1 |
| Skipped / Not executed | 0 |
| Pass rate (of executed) | 99.86% |
| Critical failed | 0 of 152 (0.0%) |
| Retried once | 0 |

## By category
| Category | Passed | Failed | Skipped |
|---|---|---|---|
| Analysis Path | 13 | 0 | 0 |
| Api Rbac | 85 | 0 | 0 |
| Auth Ui | 37 | 0 | 0 |
| Batch Crud Forms | 41 | 0 | 0 |
| Batch Tabs | 16 | 0 | 0 |
| Deploy Smoke | 28 | 0 | 0 |
| Lifecycle Ui | 31 | 0 | 0 |
| Rbac Ui | 79 | 0 | 0 |
| Responsive Simulator | 42 | 0 | 0 |
| Route Guard Nav | 83 | 0 | 0 |
| Samples Upload | 24 | 0 | 0 |
| Session Errors Regression | 41 | 0 | 0 |
| View Elements | 176 | 0 | 0 |
| Wide Overview Settings | 40 | 1 | 0 |

## Failed tests
- `test_signature_box_fits_the_dark_theme_and_has_a_hint` (Wide Overview Settings): AssertionError: the hint should disappear once you draw
assert not True
 +  where True = is_displayed()
 +    where is_displayed = <selenium.webdriver.remote.webelement.WebElement (session="c0d4b2be4e3a09ae3cc75d225d972533", element="f.9CF243A255FC5E950E68183B572F8C1D.d.B4DA3228734603F0203C47EA2F68DDDC.e.3314")>.is_displayed
 +      where <selenium.webdriver.remote.webelement.WebElement (session="
