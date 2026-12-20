"""Page objects for every screen. Locators come from docs/TEST_IDS.md (testTag == resource-id)."""
import re
import time

from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import TimeoutException

from pages.base_page import BasePage


class LoginPage(BasePage):
    TITLE = "login_title_text"
    EMAIL = "login_email_input"
    PASSWORD = "login_password_input"
    SUBMIT = "login_submit_btn"
    ERROR = "login_error_banner"

    def wait_loaded(self):
        self.wait_visible(self.TITLE, 30)
        return self

    def login(self, email, password):
        self.type(self.EMAIL, email)
        self.type(self.PASSWORD, password)
        self.hide_keyboard()
        self.tap(self.SUBMIT)

    def error_text(self):
        return self.wait_visible(self.ERROR).text

    def is_login_screen(self):
        return self.is_visible(self.TITLE)


class SetPasswordPage(BasePage):
    """Forced first step for an account that still has a temporary password."""
    TITLE = "set_password_title_text"
    OLD = "set_password_old_input"
    NEW = "set_password_new_input"
    CONFIRM = "set_password_confirm_input"
    SAVE = "set_password_save_btn"
    LOGOUT = "set_password_logout_btn"
    ERROR = "set_password_error_banner"

    def submit(self, old, new, confirm):
        self.type(self.OLD, old)
        self.type(self.NEW, new)
        self.type(self.CONFIRM, confirm)
        self.hide_keyboard()
        self.tap(self.SAVE)

    def error_text(self):
        return self.wait_visible(self.ERROR).text


class NavBar(BasePage):
    TABS = {"dashboard": "nav_dashboard_tab", "batches": "nav_batches_tab", "twin": "nav_digital_twin_tab",
            "afie": "nav_afie_tab", "alerts": "nav_alerts_tab", "profile": "nav_profile_tab"}
    TITLES = {"dashboard": "dashboard_title_text", "batches": "batches_title_text", "twin": "twin_title_text",
              "afie": "afie_title_text", "alerts": "alerts_title_text", "profile": "profile_title_text"}
    BADGE = "nav_alerts_badge_text"

    def go(self, name):
        self.tap(self.TABS[name])
        self.wait_visible(self.TITLES[name])

    def visible(self) -> bool:
        return self.is_visible(self.TABS["dashboard"])

    def settings(self):
        """Profile, then the gear (only shown to accounts with something to manage)."""
        self.go("profile")
        self.tap("settings_gear_btn")
        self.wait_visible("settings_title_text")

    def badge_count(self):
        """The unread number, from the Alerts tab's description "Alerts, N unread" (the badge itself is hidden from accessibility).
        Compose puts that description on a node inside the tagged tab, not on the tab node. No description means nothing unread."""
        self.wait_visible(self.TABS["alerts"])
        inside = self.d.find_elements(AppiumBy.XPATH, f'//*[@resource-id="{self.TABS["alerts"]}"]//*[contains(@content-desc, " unread")]')
        found = re.search(r"(\d+) unread", inside[0].get_attribute("content-desc")) if inside else None
        return int(found.group(1)) if found else 0

    def wait_badge_matches(self, expected, timeout=40):
        """Wait until the unread number in the tab equals expected() (a callable, read again on every look).
        The app learns of new server alerts by asking for a sync token every 5 s while a screen is open, so on a busy CI emulator
        the badge trails the server by a few seconds. This waits for that convergence; it does not retry the test. Returns the badge."""
        deadline = time.time() + timeout
        seen = (None, None)
        while time.time() < deadline:
            seen = (self.badge_count(), expected())
            if seen[0] == seen[1]:
                return seen[0]
            time.sleep(1)
        raise AssertionError(f"the badge did not catch up with the server within {timeout} s: badge {seen[0]}, server {seen[1]}")


class DashboardPage(BasePage):
    CARDS = ["dashboard_total_card", "dashboard_active_card", "dashboard_completed_card",
             "dashboard_yield_card", "dashboard_temp_card", "dashboard_ph_card"]
    CHARTS = ["dashboard_status_chart", "dashboard_temp_chart", "dashboard_ph_chart", "dashboard_yield_chart"]

    def wait_loaded(self):
        self.wait_visible("dashboard_total_card", 25)
        return self

    def card_text(self, tag):
        return self.wait_visible(tag).text or self.attr(tag, "content-desc") or ""


class BatchesPage(BasePage):
    SEARCH = "batches_search_input"
    ADD = "batches_add_btn"
    IMPORT_CSV = "batches_import_csv_btn"
    FILTER_TOGGLE = "batches_filter_toggle_btn"
    COUNT = "batches_count_text"
    EMPTY = "batches_empty_text"
    LIST = "batches_list"
    NEXT = "batches_next_btn"
    PREV = "batches_prev_btn"
    PAGE = "batches_page_text"
    STATUS_DD = "batches_status_dropdown"
    ORGANISM = "batches_organism_input"
    CLEAR = "batches_clear_filters_btn"

    def wait_loaded(self):
        self.wait_visible("batches_title_text")
        self._wait(25).until(lambda d: self.exists("batches_item_0_card") or self.exists(self.EMPTY) or self.exists("batches_error_banner"))
        return self

    def search(self, term):
        self.type(self.SEARCH, term)
        self.hide_keyboard()

    def count(self) -> int:
        return int(self.wait_visible(self.COUNT).text.split()[0])

    def wait_count(self, n, timeout=15):
        self._wait(timeout).until(lambda d: int(d.find_element("id", self.COUNT).text.split()[0]) == n)

    def item_codes(self):
        self.close_filters()
        rows = self.list_rows("batches_item_", "code_text")
        return [rows[i] for i in sorted(rows)]

    def open_first(self):
        self.tap("batches_item_0_card")

    def open_filters(self):
        if not self.exists("batches_filters_panel"):
            self.tap(self.FILTER_TOGGLE)
            self.wait_visible("batches_filters_panel")

    def close_filters(self):
        """The open filter panel leaves the result list no room on a phone screen."""
        if self.exists("batches_filters_panel"):
            self.tap(self.FILTER_TOGGLE)
            self.wait_gone("batches_filters_panel")

    def filter_status(self, value):
        self.open_filters()
        self.tap(self.STATUS_DD)
        self.tap(f"{self.STATUS_DD}_option_{value or 'all'}_btn")

    def page_number(self) -> int:
        return int(self.wait_visible(self.PAGE).text.split()[-1])


class BatchFormPage(BasePage):
    FIELDS = {"code": "batch_form_code_input", "name": "batch_form_name_input", "organism": "batch_form_organism_input",
              "notes": "batch_form_notes_input"}
    NUMS = ["volume", "target_temp", "current_temp", "target_ph", "current_ph", "do", "substrate", "biomass", "yield"]
    SAVE = "batch_form_save_btn"
    CANCEL = "batch_form_cancel_btn"
    ERROR = "batch_form_error_banner"
    STATUS_DD = "batch_form_status_dropdown"

    def wait_loaded(self):
        self.wait_visible("batch_form_title_text")
        return self

    def fill(self, code=None, name=None, organism=None, **nums):
        if code is not None:
            self.type(self.FIELDS["code"], code)
        if name is not None:
            self.type(self.FIELDS["name"], name)
        if organism is not None:
            self.type(self.FIELDS["organism"], organism)
        for k, v in nums.items():
            self.type(f"batch_form_{k}_input", str(v))
        self.hide_keyboard()

    def set_status(self, value):
        self.tap(self.STATUS_DD)
        self.tap(f"{self.STATUS_DD}_option_{value}_btn")

    def save(self):
        self.tap(self.SAVE)

    def tap(self, tag):
        if tag != self.CANCEL:
            return super().tap(tag)
        # Cancel is the last control of a long form. A tap on the element's centre can land under the system gesture bar at the very bottom of
        # the screen and do nothing (twice in a row, in CI): press the upper part of the button, which is on screen, and say where it was.
        self.scroll_to(tag)
        el = self.wait_visible(tag)
        screen = self.d.get_window_size()
        # scroll_to stops as soon as ANY part of the button shows; in CI only its top 25 px were on screen (rect height 25, y 2375 of 2400)
        for _ in range(6):
            r = el.rect
            if r["height"] >= 100 and r["y"] + r["height"] <= screen["height"] - 160:
                break
            self._swipe("down")
            el = self.wait_visible(tag)
        where = []
        for _ in range(2):
            r = el.rect
            x, y = int(r["x"] + r["width"] / 2), int(r["y"] + min(r["height"] * 0.3, max(r["height"] - 4, 1)))
            where.append(f"rect={r} tapped=({x},{y}) screen={screen}")
            self.d.execute_script("mobile: clickGesture", {"x": x, "y": y})
            try:
                self._wait(3).until(lambda d: not d.find_elements("id", tag))
                return None
            except TimeoutException:
                self.scroll_to(tag)
                el = self.wait_visible(tag)
        raise AssertionError("Cancel did not close the form: " + " | ".join(where))

    def error_text(self):
        return self.wait_visible(self.ERROR).text


class BatchDetailPage(BasePage):
    CODE = "batch_detail_code_text"
    EDIT = "batch_detail_edit_btn"
    DELETE = "batch_detail_delete_btn"
    UPLOAD = "batch_detail_upload_photo_btn"
    BACK = "batch_detail_back_btn"

    def wait_loaded(self):
        self.wait_visible(self.CODE, 20)
        return self

    def delete_confirm(self):
        self.tap(self.DELETE)
        self.wait_visible("batch_detail_delete_dialog")
        self.tap("batch_detail_delete_confirm_btn")


class TwinPage(BasePage):
    RUN = "twin_run_btn"
    ERROR = "twin_error_banner"
    CHART = "twin_chart"

    @staticmethod
    def _same(shown: str, wanted) -> bool:
        shown = (shown or "").strip()
        try:
            return float(shown) == float(wanted)
        except ValueError:
            return shown == str(wanted)

    def set(self, **vals):
        for k, v in vals.items():
            tag = f"twin_{k}_input"
            for _ in range(3):   # a value typed into a Compose field is occasionally not taken (the run then used the old one): read it back
                self.type(tag, str(v))
                if self._same(self.text(tag), v):   # text() re-finds the field when Compose recomposes it between finding and reading
                    break
        self.hide_keyboard()

    def run(self):
        self.tap(self.RUN)


class AfiePage(BasePage):
    EVALUATE = "afie_evaluate_btn"
    AI = "afie_ai_btn"
    OVERALL = "afie_overall_text"
    ERROR = "afie_error_banner"

    def set(self, **vals):
        for k, v in vals.items():
            self.type(f"afie_{k}_input", str(v))
        self.hide_keyboard()

    def evaluate(self):
        self.tap(self.EVALUATE)


class AlertsPage(BasePage):
    DD = "alerts_severity_dropdown"
    LIST = "alerts_list"

    def wait_loaded(self):
        self.wait_visible("alerts_title_text")
        # any row: a list that kept its scroll position does not compose row 0
        self._wait(20).until(lambda d: d.find_elements("xpath", "//*[starts-with(@resource-id,'alerts_item_')]") or self.exists("alerts_empty_text") or self.exists("alerts_error_banner"))
        return self

    def filter(self, value):
        self.tap(self.DD)
        self.tap(f"{self.DD}_option_{value or 'all'}_btn")

    def severities(self):
        out, i = [], 0
        while self.exists(f"alerts_item_{i}_severity_text"):
            out.append(self.find(f"alerts_item_{i}_severity_text").text.lower())
            i += 1
        return out


class ProfilePage(BasePage):
    FULLNAME = "profile_fullname_input"
    ORG = "profile_org_input"
    BIO = "profile_bio_input"
    SAVE = "profile_save_btn"
    ROLE = "profile_role_text"
    EMAIL = "profile_email_text"
    STATUS = "profile_status_text"
    ERROR = "profile_error_banner"
    OLD = "profile_old_password_input"
    NEW = "profile_new_password_input"
    CONFIRM = "profile_confirm_password_input"
    CHANGE_PW = "profile_change_password_btn"
    LOGOUT = "profile_logout_btn"
    ADMIN_CARD = "profile_admin_users_card"
    # both forms are collapsed until their button is tapped
    FORMS = {"profile_edit_toggle_btn": ("profile_fullname_input", "profile_org_input", "profile_bio_input", "profile_save_btn"),
             "profile_password_toggle_btn": ("profile_old_password_input", "profile_new_password_input",
                                             "profile_confirm_password_input", "profile_change_password_btn")}

    def scroll_to(self, tag) -> bool:
        if super().scroll_to(tag):
            return True
        for toggle, fields in self.FORMS.items():
            if tag in fields and super().scroll_to(toggle):
                self._shown(toggle).click()
                return super().scroll_to(tag)
        return False
