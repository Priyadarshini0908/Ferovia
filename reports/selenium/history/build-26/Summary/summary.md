# Selenium test summary (build #26, commit b6673b7)

Target: https://priyadarshini0908.github.io/Ferovia/ · Deployment: OK: live app.js matches web/app.js

| Metric | Value |
|---|---|
| Total test cases | 706 |
| Executed | 706 |
| Passed | 703 |
| Failed | 3 |
| Skipped / Not executed | 0 |
| Pass rate (of executed) | 99.58% |
| Critical failed | 2 of 152 (1.32%) |
| Retried once | 0 |

## By category
| Category | Passed | Failed | Skipped |
|---|---|---|---|
| Analysis Path | 13 | 0 | 0 |
| Api Rbac | 85 | 0 | 0 |
| Auth Ui | 37 | 0 | 0 |
| Batch Crud Forms | 36 | 0 | 0 |
| Batch Tabs | 15 | 1 | 0 |
| Deploy Smoke | 28 | 0 | 0 |
| Lifecycle Ui | 22 | 0 | 0 |
| Rbac Ui | 77 | 2 | 0 |
| Responsive Simulator | 42 | 0 | 0 |
| Route Guard Nav | 83 | 0 | 0 |
| Samples Upload | 23 | 0 | 0 |
| Session Errors Regression | 41 | 0 | 0 |
| View Elements | 176 | 0 | 0 |
| Wide Overview Settings | 25 | 0 | 0 |

## Failed tests
- `test_batch_detail_controls[batch_detail_reading_add_btn-admin]` (Rbac Ui, critical): AssertionError: batch_detail_reading_add_btn wrong for admin
assert False
- `test_batch_detail_controls[batch_detail_sample_add_btn-admin]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="981740844d50eb4fa5cfdc717cc6d438")>, 'batch_detail_code_text', 40)
- `test_every_process_section_has_its_own_empty_state_on_a_new_batch` (Batch Tabs): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="ad00a7b6bfc14b9050a3a91eab1af710")>, 'process_readings_empty_text', 20)
