# Selenium test summary (build #1, commit bdb9503)

Target: https://priyadarshini0908.github.io/Ferovia/ · Deployment: OK: live app.js matches web/app.js

| Metric | Value |
|---|---|
| Total test cases | 412 |
| Executed | 412 |
| Passed | 408 |
| Failed | 4 |
| Skipped / Not executed | 0 |
| Pass rate (of executed) | 99.03% |
| Critical failed | 0 of 90 (0.0%) |
| Retried once | 0 |

## By category
| Category | Passed | Failed | Skipped |
|---|---|---|---|
| Api Rbac | 65 | 0 | 0 |
| Auth Ui | 31 | 0 | 0 |
| Batch Crud Forms | 28 | 0 | 0 |
| Deploy Smoke | 21 | 0 | 0 |
| Rbac Ui | 24 | 3 | 0 |
| Route Guard Nav | 67 | 0 | 0 |
| Samples Upload | 6 | 1 | 0 |
| Session Errors Regression | 18 | 0 | 0 |
| View Elements | 148 | 0 | 0 |

## Failed tests
- `test_signed_in_banner_names_role[admin]` (Rbac Ui): assert (True and 'admin' in '')
 +  where True = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="63f328a886854182342f5529976942d7")>, 'dashboard_signed_in_text', 40)
 +  and   '' = <built-in method lower of str object at 0x75f66542f5f0>()
 +    where <built-in method lower of str object at 0x75f66542f5f0> = ''.lower
 +      where '' = <selenium.webdriver.remote.webelement.WebElement (
- `test_signed_in_banner_names_role[operator]` (Rbac Ui): assert (True and 'operator' in '')
 +  where True = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="63f328a886854182342f5529976942d7")>, 'dashboard_signed_in_text', 40)
 +  and   '' = <built-in method lower of str object at 0x75f66542f5f0>()
 +    where <built-in method lower of str object at 0x75f66542f5f0> = ''.lower
 +      where '' = <selenium.webdriver.remote.webelement.WebElemen
- `test_viewer_sees_read_only_banner` (Rbac Ui): assert ('read-only' in 'dashboard\nbatches\nsimulator\nalerts\nprofile' or 'read only' in 'dashboard\nbatches\nsimulator\nalerts\nprofile')
 +  where 'dashboard\nbatches\nsimulator\nalerts\nprofile' = <built-in method lower of str object at 0x75f6611796b0>()
 +    where <built-in method lower of str object at 0x75f6611796b0> = 'Dashboard\nBatches\nSimulator\nAlerts\nProfile'.lower
 +      where 'D
- `test_add_sample_with_od600_only_is_enough` (Samples Upload): assert (False)
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="2d276a0ea3e1c7f7449ffa44c77cbb2f")>, 'batch_detail_sample_0_row', 30)
