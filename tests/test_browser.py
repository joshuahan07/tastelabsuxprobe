"""Browser control against the fixture site (tests/fixtures/site)."""

from agent.browser import changed_pixels, screens_differ


def open_fixture(browser, served):
    browser.open(f"{served}/index.html")
    browser.take_notices()


def test_serves_and_reports_page_paths(browser, served):
    open_fixture(browser, served)
    assert browser.current_page() == "/"
    browser.click(100, 400)  # Details link
    assert browser.current_page() == "/page2.html"
    browser.back()
    assert browser.current_page() == "/"


def test_screenshot_is_viewport_png(browser, served):
    open_fixture(browser, served)
    png = browser.screenshot()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    from PIL import Image
    import io
    assert Image.open(io.BytesIO(png)).size == browser.viewport


def test_identical_screens_do_not_differ(browser, served):
    open_fixture(browser, served)
    a = browser.screenshot()
    b = browser.screenshot()
    assert changed_pixels(a, b) == 0
    assert not screens_differ(a, b)


def test_working_click_changes_screen(browser, served):
    open_fixture(browser, served)
    before = browser.screenshot()
    browser.click(100, 100)
    assert screens_differ(before, browser.screenshot())


def test_dead_click_does_not_change_screen_even_with_hover_style(browser, served):
    open_fixture(browser, served)
    before = browser.screenshot()
    browser.click(100, 200)  # has a :hover colour but no handler
    assert not screens_differ(before, browser.screenshot())


def test_typing_changes_screen(browser, served):
    open_fixture(browser, served)
    browser.click(520, 95)
    before = browser.screenshot()
    browser.type_text("Alex")
    assert screens_differ(before, browser.screenshot())
    before = browser.screenshot()
    browser.type_text("l")  # a single narrow character is still a visible change
    assert screens_differ(before, browser.screenshot())
    assert browser.page.input_value("#name") == "Alexl"


def test_page_scroll_is_measured(browser, served):
    open_fixture(browser, served)
    assert browser.scroll_offset() == 0
    browser.scroll("down")
    assert browser.scroll_offset() == 600
    browser.scroll("up")
    assert browser.scroll_offset() == 0


def test_inner_panel_scroll_is_measured(browser, served):
    open_fixture(browser, served)
    browser.scroll("down", 1050, 250)  # over the overflow panel
    assert browser.page.evaluate("document.getElementById('panel').scrollTop") > 0
    assert browser.page.evaluate("window.scrollY") == 0
    assert browser.scroll_offset() > 0


def test_confirm_dialog_is_accepted_and_reported(browser, served):
    open_fixture(browser, served)
    result = browser.click(300, 100)
    assert any("Delete this?" in n for n in result.notices)
    assert browser.page.inner_text("#confirm") == "Deleted"


def test_download_is_reported(browser, served):
    open_fixture(browser, served)
    result = browser.click(300, 200)
    assert any("report.csv" in n for n in result.notices)


def test_local_storage_setup_survives_reload(browser, served):
    open_fixture(browser, served)
    browser.set_local_storage({"seed": "planted"})
    browser.reload()
    assert browser.page.inner_text("#seed") == "Seed: planted"


def test_in_viewport(browser):
    assert browser.in_viewport(0, 0)
    assert browser.in_viewport(1279, 799)
    assert not browser.in_viewport(1280, 10)
    assert not browser.in_viewport(10, -1)
