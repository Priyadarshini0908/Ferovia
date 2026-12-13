"""Base page object: explicit waits only (no sleep). Every locator is a Compose testTag (resource-id)."""
import time

from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException, TimeoutException
from selenium.webdriver.support.ui import WebDriverWait

from automation.config import settings


class Node:
    """A found element whose .text also reads the Compose child nodes.

    A testTag on a Row, Card or chip marks a container with no text of its own; the visible text is on its children.
    """

    def __init__(self, el):
        self._el = el

    def __getattr__(self, name):
        return getattr(self._el, name)

    @property
    def text(self) -> str:
        own = self._el.text
        if own and own != "null":
            return own
        if (self._el.get_attribute("className") or "").endswith("EditText"):
            return ""   # an empty input: its child is the label, not a value
        parts = (child.text for child in self._el.find_elements(AppiumBy.XPATH, ".//*"))
        return " ".join(t for t in parts if t and t != "null")


class BasePage:
    def __init__(self, driver):
        self.d = driver

    # ---- locating -------------------------------------------------------
    def _wait(self, timeout=None):
        return WebDriverWait(self.d, timeout or settings.EXPLICIT_WAIT, poll_frequency=0.25,
                             ignored_exceptions=(NoSuchElementException, StaleElementReferenceException))

    def _shown(self, tag):
        """The element if it is on screen now, else None. Never scrolls."""
        for el in self.d.find_elements(AppiumBy.ID, tag):
            try:
                if el.is_displayed():
                    return el
            except StaleElementReferenceException:
                pass
        return None

    def find(self, tag, timeout=None):
        return self.wait_visible(tag, timeout)

    def exists(self, tag) -> bool:
        return len(self.d.find_elements(AppiumBy.ID, tag)) > 0

    def is_visible(self, tag, timeout=None) -> bool:
        """Looks on the whole screen (scrolling), so that "not visible" is never just "below the fold"."""
        end = time.monotonic() + (timeout or settings.SHORT_WAIT)
        while True:
            if self._shown(tag):
                return True
            if time.monotonic() >= end:
                return self.scroll_to(tag)
            time.sleep(0.25)

    def wait_visible(self, tag, timeout=None):
        start = time.monotonic()
        end = start + (timeout or settings.EXPLICIT_WAIT)
        next_scroll = start + 2.5   # give a loading screen time before moving it
        while True:
            el = self._shown(tag)
            if el is not None:
                return Node(el)
            now = time.monotonic()
            if now >= next_scroll:
                if self.scroll_to(tag):
                    continue
                next_scroll = time.monotonic() + 3
            if now >= end:
                raise TimeoutException(f"'{tag}' not visible")
            time.sleep(0.25)

    def wait_gone(self, tag, timeout=None) -> bool:
        return self._wait(timeout).until(lambda d: len(d.find_elements(AppiumBy.ID, tag)) == 0,
                                         message=f"'{tag}' still present")

    def _scrollable(self) -> bool:
        return bool(self.d.find_elements(AppiumBy.ANDROID_UIAUTOMATOR, "new UiSelector().scrollable(true)"))

    def _swipe(self, direction: str) -> bool:
        """One slow scroll gesture in the middle of the screen. Returns False at the end of the content."""
        size = self.d.get_window_size()
        return bool(self.d.execute_script("mobile: scrollGesture", {
            "left": int(size["width"] * 0.1), "top": int(size["height"] * 0.25), "width": int(size["width"] * 0.8),
            "height": int(size["height"] * 0.45), "direction": direction, "percent": 0.8, "speed": 1500}))

    def _settle(self, tag):
        """Wait until the element stops moving: a tap on a moving list only stops the scroll and is lost."""
        previous = None
        for _ in range(12):
            el = self._shown(tag)
            try:
                rect = el.rect if el is not None else None
            except StaleElementReferenceException:
                rect = None
            if rect is not None and rect == previous:
                return
            previous = rect
            time.sleep(0.25)

    def scroll_to(self, tag) -> bool:
        """Scroll a Compose screen down, then back up, until the tag is on screen."""
        if self._shown(tag):
            return True
        self.hide_keyboard()
        if self._shown(tag):
            return True
        if not self._scrollable():
            return False
        for direction, limit in (("down", 15), ("up", 25)):
            for _ in range(limit):
                more = self._swipe(direction)
                if self._shown(tag):
                    self._settle(tag)
                    return True
                if not more:
                    break
        return False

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
