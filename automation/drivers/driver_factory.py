"""Creates Appium UiAutomator2 sessions. One device per xdist worker (DEVICE_NAMES=a,b,c)."""
import os

from appium import webdriver
from appium.options.android import UiAutomator2Options

from automation.config import settings


def device_for_worker() -> str:
    wid = os.getenv("PYTEST_XDIST_WORKER", "gw0")
    idx = int(wid.replace("gw", "") or 0)
    names = settings.DEVICE_NAMES
    return names[idx % len(names)]


def create_driver():
    opts = UiAutomator2Options()
    opts.platform_name = "Android"
    opts.automation_name = "UiAutomator2"
    opts.udid = device_for_worker()
    opts.device_name = opts.udid
    opts.app = settings.APK_PATH
    opts.app_package = settings.APP_PACKAGE
    opts.app_wait_activity = "*"
    opts.auto_grant_permissions = True
    opts.new_command_timeout = 300
    opts.no_reset = True
    opts.set_capability("appium:uiautomator2ServerInstallTimeout", 120000)
    opts.set_capability("appium:adbExecTimeout", 60000)
    drv = webdriver.Remote(settings.APPIUM_URL, options=opts)
    drv.implicitly_wait(0)  # explicit waits only
    # Compose exposes testTag as a bare resource-id ("login_title_text"). UiAutomator2 otherwise rewrites every id
    # locator to "com.ferovia.app:id/<tag>", which never matches anything in this app.
    drv.update_settings({"disableIdLocatorAutocompletion": True})
    return drv
