# Selenium test summary (build #4, commit 7bb6a97)

Target: https://priyadarshini0908.github.io/Ferovia/ · Deployment: OK: live app.js matches web/app.js

| Metric | Value |
|---|---|
| Total test cases | 494 |
| Executed | 493 |
| Passed | 470 |
| Failed | 23 |
| Skipped / Not executed | 1 |
| Pass rate (of executed) | 95.33% |
| Critical failed | 4 of 101 (3.96%) |
| Retried once | 0 |

## By category
| Category | Passed | Failed | Skipped |
|---|---|---|---|
| Api Rbac | 60 | 5 | 0 |
| Auth Ui | 31 | 0 | 0 |
| Batch Crud Forms | 33 | 3 | 0 |
| Deploy Smoke | 21 | 0 | 0 |
| Rbac Ui | 21 | 6 | 0 |
| Responsive Simulator | 41 | 0 | 1 |
| Route Guard Nav | 63 | 4 | 0 |
| Samples Upload | 23 | 0 | 0 |
| Session Errors Regression | 34 | 0 | 0 |
| View Elements | 143 | 5 | 0 |

## Failed tests
- `test_batch_list_write_controls[batches-batches_add_btn-admin-True]` (Rbac Ui, critical): assert False
- `test_batch_list_write_controls[batches-batches_import_csv_btn-admin-True]` (Rbac Ui, critical): assert False
- `test_organism_editor_button_admin_only[admin-True]` (Rbac Ui): assert False
- `test_user_management_card_admin_only[admin-True]` (Rbac Ui): assert False
- `test_view_has_element[admin-afie-afie_title_text]` (View Elements): AssertionError: afie_title_text missing on afie for admin
assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="eee5b2d79f9e723aacdbf30d76c7ba40")>, 'afie_title_text', 40)
- `test_view_has_element[admin-afie-afie_subtitle_text]` (View Elements): AssertionError: afie_subtitle_text missing on afie for admin
assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="eee5b2d79f9e723aacdbf30d76c7ba40")>, 'afie_subtitle_text', 40)
- `test_view_has_element[admin-afie-afie_organism_input]` (View Elements): AssertionError: afie_organism_input missing on afie for admin
assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="eee5b2d79f9e723aacdbf30d76c7ba40")>, 'afie_organism_input', 40)
- `test_view_has_element[admin-afie-afie_evaluate_btn]` (View Elements): AssertionError: afie_evaluate_btn missing on afie for admin
assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="eee5b2d79f9e723aacdbf30d76c7ba40")>, 'afie_evaluate_btn', 40)
- `test_view_has_element[admin-afie-afie_ai_btn]` (View Elements): AssertionError: afie_ai_btn missing on afie for admin
assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="eee5b2d79f9e723aacdbf30d76c7ba40")>, 'afie_ai_btn', 40)
- `test_afie_page_for_privileged_roles[admin]` (Route Guard Nav): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="5041cf50bbf2794763b6cbe7c42f4e52")>, 'afie_title_text', 40)
- `test_role_shown_on_profile[admin]` (Rbac Ui): assert (True and 'admin' in 'role: viewer')
 +  where True = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="5041cf50bbf2794763b6cbe7c42f4e52")>, 'profile_role_text', 40)
 +  and   'role: viewer' = <built-in method lower of str object at 0x7fe5857801b0>()
 +    where <built-in method lower of str object at 0x7fe5857801b0> = 'Role: viewer'.lower
 +      where 'Role: viewer' = <selenium
- `test_edit_delete_buttons_on_detail[admin-True]` (Rbac Ui): assert False
- `test_afie_and_ai_permission[admin-200-api/afie/evaluate/]` (Api Rbac): assert 403 == 200
 +  where 403 = <Response [403]>.status_code
- `test_afie_and_ai_permission[admin-200-api/ai/recommend/]` (Api Rbac): assert 403 == 200
 +  where 403 = <Response [403]>.status_code
- `test_user_list_admin_only[admin-200]` (Api Rbac): AssertionError: assert 403 == 200
 +  where 403 = <Response [403]>.status_code
 +    where <Response [403]> = api('GET', 'api/auth/users/', 'admin')
- `test_non_admin_cannot_change_roles[operator]` (Api Rbac): KeyError: 0
- `test_non_admin_cannot_change_roles[viewer]` (Api Rbac): KeyError: 0
- `test_create_batch_via_ui[admin]` (Batch Crud Forms, critical): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="5041cf50bbf2794763b6cbe7c42f4e52")>, 'batch_form_title_text', 40)
- `test_nav_tab_visibility_by_role[admin-afie-True]` (Route Guard Nav): assert False is True
 +  where False = bool([])
 +    where [] = find_elements('css selector', '[data-testid="nav_afie_tab"]')
 +      where find_elements = <selenium.webdriver.chrome.webdriver.WebDriver (session="d38723f88e14a89a83238b6ec8e95639")>.find_elements
 +      and   'css selector' = By.CSS_SELECTOR
- `test_organisms_admin_allowed` (Route Guard Nav): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="d38723f88e14a89a83238b6ec8e95639")>, 'organisms_title_text', 40)
- `test_writer_can_open_new_batch_form[admin]` (Route Guard Nav): assert False
 +  where False = has(<selenium.webdriver.chrome.webdriver.WebDriver (session="d38723f88e14a89a83238b6ec8e95639")>, 'batch_form_title_text', 40)
- `test_delete_batch_via_ui` (Batch Crud Forms, critical): AssertionError: {"detail":"Read-only viewers cannot modify resources."}
assert 403 == 201
 +  where 403 = <Response [403]>.status_code
- `test_delete_cancel_keeps_batch` (Batch Crud Forms): AssertionError: {"detail":"Read-only viewers cannot modify resources."}
assert 403 == 201
 +  where 403 = <Response [403]>.status_code

## Skipped (Not Executed)
- Skipped: no batch option: 1 test(s)
