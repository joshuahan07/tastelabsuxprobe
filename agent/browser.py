"""Browser control for the agent: serve a site, act on it, and measure what changed.

Everything here runs on the harness side. The model only ever gets the PNG
bytes from `Browser.screenshot()` (see CLAUDE.md). URLs, scroll offsets and
pixel diffs are recorded in the step log for the detectors but never shown
to the model.
"""

from __future__ import annotations

import functools
import io
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterator
from urllib.parse import urlsplit

from PIL import Image, ImageChops

VIEWPORT = (1280, 800)  # fixed so screenshots and scroll distances compare across runs
SCROLL_STEP_PX = 600    # one "scroll" action; 0.75 of the viewport height

# Pixels whose channel difference is at or below this count as unchanged
# (absorbs anti-aliasing and compression noise).
PIXEL_NOISE = 24
# How many pixels must differ for a screen to count as changed. Screenshots are
# taken with CSS animations frozen and the caret hidden, so an untouched page
# diffs at exactly 0; one typed character is ~25 px, a checkbox tick ~1200.
# Limitation: content that moves on its own (JS carousels, live clocks) reads
# as a change after every action on that site, which hides dead ends there.
CHANGE_MIN_PIXELS = 10

# Sums scroll offsets of the window and of every scrolled inner element, so
# scrolling an overflow panel counts the same as scrolling the page.
_SCROLL_OFFSET_JS = """
() => {
  let total = window.scrollY || 0;
  const root = document.scrollingElement;
  for (const el of document.querySelectorAll('*')) {
    if (el !== root && el.scrollTop > 0) total += el.scrollTop;
  }
  return Math.round(total);
}
"""


# --- Serving sites ----------------------------------------------------------

class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - signature from the base class
        pass


@contextmanager
def serve_directory(root: str | Path) -> Iterator[str]:
    """Serve `root` over http on a free localhost port; yields the base URL."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"site folder not found: {root}")
    handler = functools.partial(_QuietHandler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


# --- Comparing screenshots --------------------------------------------------

def changed_pixels(png_a: bytes, png_b: bytes) -> int:
    """How many pixels visibly differ between two screenshots."""
    a = Image.open(io.BytesIO(png_a)).convert("RGB")
    b = Image.open(io.BytesIO(png_b)).convert("RGB")
    if a.size != b.size:
        return max(a.size[0] * a.size[1], b.size[0] * b.size[1])
    diff = ImageChops.difference(a, b).convert("L")
    mask = diff.point(lambda v: 255 if v > PIXEL_NOISE else 0)
    return mask.histogram()[255]


def screens_differ(png_a: bytes, png_b: bytes, min_pixels: int = CHANGE_MIN_PIXELS) -> bool:
    return changed_pixels(png_a, png_b) > min_pixels


# --- The browser ------------------------------------------------------------

@dataclass
class ActionResult:
    """What the harness noticed while performing one action."""
    notices: list[str] = field(default_factory=list)  # browser-chrome events a person would see
    error: str | None = None                          # the action itself failed (harness side)


class Browser:
    """A single Chromium tab at a fixed viewport, driven by mouse and keyboard only.

    Usage:
        with Browser() as b:
            b.open("http://127.0.0.1:8000/index.html")
            png = b.screenshot()
            b.click(640, 400)
    """

    def __init__(self, viewport: tuple[int, int] = VIEWPORT, headless: bool = True,
                 settle_timeout_ms: int = 2500):
        self.viewport = viewport
        self.headless = headless
        self.settle_timeout_ms = settle_timeout_ms
        self.base_url: str | None = None
        self._entry_dir = "/"
        self._pending: list[str] = []
        self._pw = None
        self._browser = None
        self._context = None
        self.page = None

    # lifecycle
    def __enter__(self) -> "Browser":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def start(self) -> None:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        self.reset()

    def reset(self) -> None:
        """Start a fresh browser context: no cookies, storage, history or extra tabs."""
        if self._context is not None:
            try:
                self._context.close()
            except Exception:
                pass
        self._pending = []
        self._context = self._browser.new_context(
            viewport={"width": self.viewport[0], "height": self.viewport[1]},
            device_scale_factor=1,
            accept_downloads=True,
        )
        self._context.on("page", self._on_new_page)
        self._attach(self._context.new_page())

    def close(self) -> None:
        for closer in (self._context, self._browser):
            try:
                if closer is not None:
                    closer.close()
            except Exception:
                pass
        self._context = None
        if self._pw is not None:
            self._pw.stop()
        self._pw = self._browser = self._context = self.page = None

    def _attach(self, page) -> None:
        self.page = page
        page.on("dialog", self._on_dialog)
        page.on("download", self._on_download)

    def _on_new_page(self, page) -> None:
        # A link opened a new tab: a person would now be looking at it.
        if page is not self.page:
            self._attach(page)
            self._pending.append("A new browser tab opened and is now in front.")

    def _on_dialog(self, dialog) -> None:
        # Native dialogs never appear in screenshots, so say what it said and press OK,
        # as a person completing the task would.
        self._pending.append(f"The page showed a browser {dialog.type} dialog saying "
                             f"\"{dialog.message}\"; OK was pressed.")
        try:
            dialog.accept()
        except Exception:
            pass

    def _on_download(self, download) -> None:
        # The download bubble is browser chrome, not part of the page screenshot.
        self._pending.append(f"The browser downloaded a file named \"{download.suggested_filename}\".")

    # navigation
    def open(self, url: str) -> None:
        self.base_url = f"{urlsplit(url).scheme}://{urlsplit(url).netloc}"
        path = urlsplit(url).path
        self._entry_dir = path.rsplit("/", 1)[0] + "/" if "/" in path else "/"
        self.page.goto(url, wait_until="load")
        self.park_mouse()
        self.settle()

    def reload(self) -> None:
        self.page.reload(wait_until="load")
        self.park_mouse()
        self.settle()

    def current_page(self) -> str:
        """Where the browser is, as a path relative to the site's entry folder.

        `/` for the entry page itself; hash routes are kept (`/#/cart`) since
        single-page sites use them as their pages. Recorded in the log only.
        """
        parts = urlsplit(self.page.url)
        path = parts.path
        if path.startswith(self._entry_dir):
            path = "/" + path[len(self._entry_dir):]
        if path.endswith("/index.html"):
            path = path[: -len("index.html")]
        if parts.netloc and self.base_url and f"{parts.scheme}://{parts.netloc}" != self.base_url:
            path = f"{parts.scheme}://{parts.netloc}{parts.path}"  # left the site
        return path + (f"#{parts.fragment}" if parts.fragment else "")

    # observation
    def screenshot(self) -> bytes:
        """PNG of the visible viewport. The only thing the model is given."""
        return self.page.screenshot(type="png", animations="disabled", caret="hide")

    def scroll_offset(self) -> int:
        try:
            return int(self.page.evaluate(_SCROLL_OFFSET_JS))
        except Exception:
            return 0

    def take_notices(self) -> list[str]:
        notices, self._pending = self._pending, []
        return notices

    # actions
    def in_viewport(self, x: int, y: int) -> bool:
        return 0 <= x < self.viewport[0] and 0 <= y < self.viewport[1]

    def park_mouse(self) -> None:
        """Move the pointer off the page so hover styles don't read as state changes."""
        try:
            self.page.mouse.move(-10, -10)
        except Exception:
            pass

    def click(self, x: int, y: int) -> ActionResult:
        return self._run(lambda: self.page.mouse.click(x, y))

    def type_text(self, text: str) -> ActionResult:
        return self._run(lambda: self.page.keyboard.type(text, delay=15))

    def press_key(self, key: str) -> ActionResult:
        return self._run(lambda: self.page.keyboard.press(key))

    def scroll(self, direction: str, x: int | None = None, y: int | None = None,
               amount: int = SCROLL_STEP_PX) -> ActionResult:
        dy = amount if direction == "down" else -amount
        cx = self.viewport[0] // 2 if x is None else x
        cy = self.viewport[1] // 2 if y is None else y

        def wheel():
            self.page.mouse.move(cx, cy)
            self.page.mouse.wheel(0, dy)
        return self._run(wheel)

    def back(self) -> ActionResult:
        return self._run(lambda: self.page.go_back(wait_until="load", timeout=5000))

    def _run(self, fn) -> ActionResult:
        result = ActionResult()
        try:
            fn()
        except Exception as e:  # an action failing is data, not a crash
            result.error = f"{type(e).__name__}: {str(e).splitlines()[0][:200]}"
        try:
            self.page.wait_for_load_state("load", timeout=5000)
        except Exception:
            pass
        self.park_mouse()
        self.settle()
        result.notices = self.take_notices()
        return result

    def settle(self) -> None:
        """Wait until the screen stops changing (transitions, toasts), up to a limit."""
        interval = 250
        waited = 0
        previous = None
        self.page.wait_for_timeout(150)
        while waited < self.settle_timeout_ms:
            current = self.screenshot()
            if previous is not None and not screens_differ(previous, current):
                return
            previous = current
            self.page.wait_for_timeout(interval)
            waited += interval

    # setup (harness only, before the model sees anything)
    def set_local_storage(self, items: dict[str, object]) -> None:
        import json

        for key, value in items.items():
            text = value if isinstance(value, str) else json.dumps(value)
            self.page.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, text])

    def run_script(self, script: str) -> None:
        self.page.evaluate(f"() => {{ {script}\n }}")
