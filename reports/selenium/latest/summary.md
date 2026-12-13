# Selenium test summary (build #7, commit a996ae9)

Target: https://priyadarshini0908.github.io/Ferovia/ · Deployment: OK: live app.js matches web/app.js

| Metric | Value |
|---|---|
| Total test cases | 612 |
| Executed | 611 |
| Passed | 586 |
| Failed | 25 |
| Skipped / Not executed | 1 |
| Pass rate (of executed) | 95.91% |
| Critical failed | 24 of 147 (16.33%) |
| Retried once | 0 |

## By category
| Category | Passed | Failed | Skipped |
|---|---|---|---|
| Api Rbac | 78 | 0 | 0 |
| Auth Ui | 33 | 0 | 0 |
| Batch Crud Forms | 36 | 0 | 0 |
| Deploy Smoke | 21 | 0 | 0 |
| Rbac Ui | 32 | 25 | 0 |
| Responsive Simulator | 43 | 0 | 1 |
| Route Guard Nav | 85 | 0 | 0 |
| Samples Upload | 23 | 0 | 0 |
| Session Errors Regression | 41 | 0 | 0 |
| View Elements | 194 | 0 | 0 |

## Failed tests
- `test_batch_detail_controls[batch_detail_edit_btn-admin]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_edit_btn-operator]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_edit_btn-qc]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_edit_btn-engineer]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_delete_btn-admin]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_delete_btn-operator]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_delete_btn-qc]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_delete_btn-engineer]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_complete_btn-admin]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_complete_btn-operator]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_complete_btn-qc]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_complete_btn-engineer]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_sample_add_btn-admin]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_sample_add_btn-operator]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_sample_add_btn-qc]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_sample_add_btn-engineer]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_upload_photo_btn-admin]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_upload_photo_btn-operator]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_upload_photo_btn-qc]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_upload_photo_btn-engineer]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_report_btn-admin]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_report_btn-operator]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_report_btn-qc]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_batch_detail_controls[batch_detail_report_btn-engineer]` (Rbac Ui, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="8bd8738adfa9453fd9753720b1f1fc6b")>, 'batch_detail_code_text', 40)
- `test_admin_settings_controls[profile_organisms_btn-admin]` (Rbac Ui): AssertionError: profile_organisms_btn wrong for admin
assert False

## Skipped (Not Executed)
- Skipped: no batch option: 1 test(s)
