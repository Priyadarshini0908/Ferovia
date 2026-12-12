# Selenium test summary (build #2, commit 09c0717)

Target: https://priyadarshini0908.github.io/Ferovia/ · Deployment: OK: live app.js matches web/app.js

| Metric | Value |
|---|---|
| Total test cases | 494 |
| Executed | 493 |
| Passed | 491 |
| Failed | 2 |
| Skipped / Not executed | 1 |
| Pass rate (of executed) | 99.59% |
| Critical failed | 0 of 101 (0.0%) |
| Retried once | 0 |

## By category
| Category | Passed | Failed | Skipped |
|---|---|---|---|
| Api Rbac | 65 | 0 | 0 |
| Auth Ui | 31 | 0 | 0 |
| Batch Crud Forms | 36 | 0 | 0 |
| Deploy Smoke | 21 | 0 | 0 |
| Rbac Ui | 25 | 2 | 0 |
| Responsive Simulator | 41 | 0 | 1 |
| Route Guard Nav | 67 | 0 | 0 |
| Samples Upload | 23 | 0 | 0 |
| Session Errors Regression | 34 | 0 | 0 |
| View Elements | 148 | 0 | 0 |

## Failed tests
- `test_signed_in_banner_names_role[operator]` (Rbac Ui): assert (True and 'operator' in '')
 +  where True = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="3f9132a8321a66bfe3806f84ff8d8451")>, 'dashboard_signed_in_text', 40)
 +  and   '' = <built-in method lower of str object at 0x7cfa52e2f5f0>()
 +    where <built-in method lower of str object at 0x7cfa52e2f5f0> = ''.lower
 +      where '' = <selenium.webdriver.remote.webelement.WebElemen
- `test_viewer_sees_read_only_banner` (Rbac Ui): assert ('read-only' in 'dashboard\nbatches\nsimulator\nalerts\nprofile' or 'read only' in 'dashboard\nbatches\nsimulator\nalerts\nprofile')
 +  where 'dashboard\nbatches\nsimulator\nalerts\nprofile' = <built-in method lower of str object at 0x7cfa4ab85230>()
 +    where <built-in method lower of str object at 0x7cfa4ab85230> = 'Dashboard\nBatches\nSimulator\nAlerts\nProfile'.lower
 +      where 'D

## Skipped (Not Executed)
- Skipped: no batch option: 1 test(s)
