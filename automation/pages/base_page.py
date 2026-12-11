"""Base page object: explicit waits only (no sleep). Every locator is a Compose testTag (resource-id)."""
import time

from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException, TimeoutException
from selenium.webdriver.support.ui import WebDriverWait

from automation.config import settings


class BasePage:
    def __init__(self, driver):
        self.d = driver

    # ---- locating -------------------------------------------------------
    def _wait(self, timeout=None):
        return WebDriverWait(self.d, timeout or settings.EXPLICIT_WAIT, poll_frequency=0.25,
                             ignored_exceptions=(NoSuchElementException, StaleElementReferenceException))

    def find(self, tag, timeout=None):
        return self._wait(timeout).until(lambda d: d.find_element(AppiumBy.ID, tag), message=f"'{tag}' not found")

    def exists(self, tag) -> bool:
        return len(self.d.find_elements(AppiumBy.ID, tag)) > 0

    def is_visible(self, tag, timeout=None) -> bool:
        try:
            self._wait(timeout or settings.SHORT_WAIT).until(lambda d: d.find_element(AppiumBy.ID, tag).is_displayed())
            return True
        except TimeoutException:
            return False

    def wait_visible(self, tag, timeout=None):
        return self._wait(timeout).until(lambda d: (lambda e: e if e.is_displayed() else False)(d.find_element(AppiumBy.ID, tag)),
                                         message=f"'{tag}' not visible")

    def wait_gone(self, tag, timeout=None) -> bool:
        return self._wait(timeout).until(lambda d: len(d.find_elements(AppiumBy.ID, tag)) == 0,
                                         message=f"'{tag}' still present")

    def scroll_to(self, tag):
        """Scroll a Compose scrollable container until the tag is on screen."""
        if self.exists(tag):
            return
        sel = ('new UiScrollable(new UiSelector().scrollable(true).instance(0))'
               f'.setMaxSearchSwipes(12).scrollIntoView(new UiSelector().resourceId("{tag}"))')
        try:
            self.d.find_element(AppiumBy.ANDROID_UIAUTOMATOR, sel)
        except NoSuchElementException:
            pass

    # ---- actions --------------------------------------------------------
    def tap(self, tag):
        self.scroll_to(tag)
        self.wait_visible(tag).click()

    def type(self, tag, text):
        self.scroll_to(tag)
        el = self.wait_visible(tag)
        el.click()
        el.clear()
        if text:
            el.send_keys(text)

    def text(self, tag) -> str:
        self.scroll_to(tag)
        el = self.wait_visible(tag)
        return el.text or el.get_attribute("content-desc") or ""

    def wait_text_contains(self, tag, fragment, timeout=None):
        return self._wait(timeout).until(
            lambda d: fragment.lower() in (d.find_element(AppiumBy.ID, tag).text or "").lower(),
            message=f"'{tag}' never contained '{fragment}'")

    def is_enabled(self, tag) -> bool:
        return self.wait_visible(tag).is_enabled()

    def attr(self, tag, name):
        return self.find(tag).get_attribute(name)

    def hide_keyboard(self):
        try:
            if self.d.is_keyboard_shown():
                self.d.hide_keyboard()
        except Exception:
            pass

    def back(self):
        self.d.back()

    def timed(self, fn):
        t = time.perf_counter()
        fn()
        return time.perf_counter() - t
