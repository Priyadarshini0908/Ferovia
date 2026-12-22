"""Base page object: explicit waits only (no sleep). Every locator is a Compose testTag (resource-id)."""
import re
import time

from appium.webdriver.common.appiumby import AppiumBy
from selenium.common.exceptions import NoSuchElementException, StaleElementReferenceException, TimeoutException
from selenium.webdriver.support.ui import WebDriverWait

from config import settings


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

    def _swipe(self, direction: str) -> None:
        """One slow scroll gesture in the middle of the screen.

        The gesture's return value ("can scroll more") is ignored: on these Compose screens it was False on every
        call, also in the middle of a long page. The end is detected from the screen instead (see _layout).
        """
        size = self.d.get_window_size()
        self.d.execute_script("mobile: scrollGesture", {
            "left": int(size["width"] * 0.1), "top": int(size["height"] * 0.25), "width": int(size["width"] * 0.8),
            "height": int(size["height"] * 0.45), "direction": direction, "percent": 0.8, "speed": 1500})

    def _swipe_in_list(self, el, direction: str, percent: float = 0.8) -> None:
        """The same gesture inside one scrollable element (a list below a fixed header)."""
        self.d.execute_script("mobile: scrollGesture", {"elementId": el.id, "direction": direction, "percent": percent, "speed": 1500})

    def _largest_scrollable(self):
        found = self.d.find_elements(AppiumBy.ANDROID_UIAUTOMATOR, "new UiSelector().scrollable(true)")
        return max(found, key=lambda e: e.rect["width"] * e.rect["height"], default=None)

    def _layout(self) -> list:
        """Where everything is now; unchanged after a swipe means there was nothing left to scroll."""
        return re.findall(r'(?:resource-id="[^"]*"|bounds="[^"]*")', self.d.page_source)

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
        for direction, limit in (("down", 24), ("up", 30)):   # a long batch page (13 sample rows) needs more than 12 swipes to reach its last button
            for _ in range(limit):
                before = self._layout()
                self._swipe(direction)
                if self._shown(tag):
                    self._settle(tag)
                    return True
                if self._layout() == before:
                    break
        # A swipe that starts on a fixed header (or on a picture that fills a landscape screen) does not move the list under it:
        # try once more inside the list itself, towards the end first and then back to the top.
        for direction in ("down", "up"):
            for _ in range(18):
                el = self._largest_scrollable()
                if el is None:
                    break
                before = self._layout()
                try:
                    self._swipe_in_list(el, direction)
                except StaleElementReferenceException:
                    continue
                if self._shown(tag):
                    self._settle(tag)
                    return True
                if self._layout() == before:
                    break
        return False

    def list_rows(self, prefix: str, suffix: str) -> dict:
        """{index: text} of every row of a lazy list: only the rows on screen exist, so scroll and collect."""
        rows = {}
        xpath = f"//*[starts-with(@resource-id,'{prefix}') and contains(@resource-id,'_{suffix}')]"
        for _ in range(20):
            for el in self.d.find_elements(AppiumBy.XPATH, xpath):
                try:
                    rid = el.get_attribute("resource-id")
                    if rid.endswith("_" + suffix):
                        rows[int(rid[len(prefix):].split("_")[0])] = Node(el).text
                except StaleElementReferenceException:
                    pass
            before = self._layout()
            el = self._largest_scrollable()
            if el is None:
                break
            try:
                self._swipe_in_list(el, "down", 0.5)   # half a list height, so no row is skipped
            except StaleElementReferenceException:
                continue
            if self._layout() == before:
                break
        return rows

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
        for attempt in range(4):   # a recomposing Compose node can go stale between finding it and reading it
            try:
                el = self.wait_visible(tag)
                return el.text or el.get_attribute("content-desc") or ""
            except StaleElementReferenceException:
                if attempt == 3:
                    raise
                time.sleep(0.5)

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
