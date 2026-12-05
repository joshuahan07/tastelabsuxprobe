"""Playwright side of the agent: drive Chromium, take screenshots, execute actions.

Anything in this module may read the DOM (to wait for loads, fingerprint the
page, or dismiss cookie banners). None of what it reads is ever sent to the
model; the model only receives the PNG returned by `screenshot()`.
"""

import hashlib
import io
import math
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

VIEWPORT = (1280, 720)

# Image limits for models that accept computer_toolset_20260801.
MAX_LONG_EDGE = 2576
MAX_VISUAL_TOKENS = 4784  # ceil(w / 28) * ceil(h / 28)

# One scroll "click" from the model moves this many pixels.
SCROLL_PX_PER_UNIT = 100

# Labels the harness may click to clear a consent banner. Reject-style options
# only: the harness never accepts cookies on the user's behalf.
COOKIE_REJECT_LABELS = re.compile(
    r"^\s*(reject( all)?|decline( all)?|deny( all)?|refuse( all)?|"
    r"(use |allow )?(only )?(strictly )?(necessary|essential|required) (cookies )?only|"
    r"continue without accepting|no,? thanks)\s*$",
    re.IGNORECASE,
)
COOKIE_REJECT_SELECTORS = [
    "#onetrust-reject-all-handler",
    "#CybotCookiebotDialogBodyButtonDecline",
    "button[data-testid='uc-deny-all-button']",
    ".cc-deny",
    "#didomi-notice-disagree-button",
]

# xdotool-style key names the model uses -> Playwright key names.
KEY_ALIASES = {
    "return": "Enter", "enter": "Enter", "kp_enter": "Enter",
    "backspace": "Backspace", "delete": "Delete", "tab": "Tab",
    "escape": "Escape", "esc": "Escape", "space": "Space",
    "up": "ArrowUp", "down": "ArrowDown", "left": "ArrowLeft", "right": "ArrowRight",
    "page_up": "PageUp", "pageup": "PageUp", "prior": "PageUp",
    "page_down": "PageDown", "pagedown": "PageDown", "next": "PageDown",
    "home": "Home", "end": "End",
    "ctrl": "Control", "control": "Control", "alt": "Alt", "shift": "Shift",
    "super": "Meta", "cmd": "Meta", "command": "Meta", "meta": "Meta", "win": "Meta",
}
# Compared lowercased, after to_playwright_key().
BACK_COMBOS = {"alt+arrowleft", "meta+[", "meta+arrowleft", "browserback"}


def fit_size(width, height):
    """Largest size <= (width, height) that fits the model's image limits."""
    scale = min(1.0, MAX_LONG_EDGE / max(width, height))
    while math.ceil(width * scale / 28) * math.ceil(height * scale / 28) > MAX_VISUAL_TOKENS:
        scale *= 0.98
    return int(width * scale), int(height * scale)


def to_playwright_key(combo):
    parts = [p for p in re.split(r"\+", combo.strip()) if p]
    mapped = []
    for part in parts:
        alias = KEY_ALIASES.get(part.lower())
        if alias:
            mapped.append(alias)
        elif len(part) == 1:
            mapped.append(part)
        else:
            mapped.append(part[0].upper() + part[1:])  # F5, Insert, ...
    return "+".join(mapped)


@dataclass
class Shot:
    png: bytes        # exactly what the model sees
    width: int        # size of that image
    height: int


class Browser:
    def __init__(self, headless=True, viewport=VIEWPORT):
        self.viewport = viewport
        self.sent_size = fit_size(*viewport)
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=headless)
        # device_scale_factor=1 keeps screenshot pixels equal to CSS pixels.
        self._context = self._browser.new_context(
            viewport={"width": viewport[0], "height": viewport[1]},
            device_scale_factor=1,
        )
        self.page = self._context.new_page()
        self.cursor = (viewport[0] // 2, viewport[1] // 2)
        # A download shows up in the browser's own UI, which page screenshots
        # leave out. Record it and draw a download notice on the next
        # screenshot, as a person would see one, so an export that works
        # doesn't look like a dead click. Nothing on the page itself changes.
        self._downloads = []
        self._notice = None
        self.page.on("download", lambda d: self._downloads.append(d))
        # A new document (reload, goto, back) wipes the drawn dropdown list, so
        # forget it; otherwise the next click is swallowed as "closing" a list
        # that is no longer there.
        self._select_rows = None
        self.page.on("domcontentloaded", lambda _: setattr(self, "_select_rows", None))

    def close(self):
        try:
            self._context.close()
            self._browser.close()
        finally:
            self._pw.stop()

    # ---- page state -------------------------------------------------------

    def goto(self, url):
        self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
        self.wait_for_settle()

    def wait_for_settle(self, network_idle_ms=2500, settle_ms=300):
        """Wait for the page to finish loading before the next screenshot."""
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=10000)
        except PlaywrightTimeout:
            pass
        try:
            self.page.wait_for_load_state("networkidle", timeout=network_idle_ms)
        except PlaywrightTimeout:
            pass  # sites with polling or analytics never go idle
        self.page.wait_for_timeout(settle_ms)
        self._wait_for_scroll_to_stop()

    def _wait_for_scroll_to_stop(self, interval_ms=100, max_ms=2000):
        """Smooth scrolling (e.g. an in-page nav link) keeps moving the page after
        load settles. A screenshot taken mid-scroll shows controls where they
        won't be when the click lands, so wait until the scroll position holds."""
        js = "[scrollX, scrollY, document.scrollingElement ? document.scrollingElement.scrollTop : 0]"
        try:
            last = self.page.evaluate(js)
            for _ in range(max_ms // interval_ms):
                self.page.wait_for_timeout(interval_ms)
                now = self.page.evaluate(js)
                if now == last:
                    return
                last = now
        except PlaywrightError:
            pass

    @property
    def url(self):
        return self.page.url

    def fingerprint(self):
        """Cheap page-state fingerprint.

        url + content_length is the baseline. content_hash catches changes that
        keep the length (a class swapped for one of equal length, such as a
        size button becoming selected). form_hash catches typed values and
        checkbox/radio state, which live in DOM properties, not in the HTML.
        """
        try:
            html = self.page.content()
            form = self.page.evaluate(
                "[...document.querySelectorAll('input,textarea,select')].map(e =>"
                " (e.type === 'checkbox' || e.type === 'radio') ? (e.checked ? '1' : '0') : e.value"
                ").join('\\u0001')")
        except PlaywrightError:
            html, form = None, None  # mid-navigation
        digest = lambda s: hashlib.sha1(s.encode()).hexdigest()[:16] if s is not None else None
        return {"url": self.page.url, "content_length": len(html) if html is not None else -1,
                "content_hash": digest(html), "form_hash": digest(form)}

    def settled_fingerprint(self, gap_ms=400):
        """Fingerprint plus whether the page changes on its own (timers, carousels).

        On such a page a hash difference after an action proves nothing, so
        the caller falls back to length and form state.
        """
        first = self.fingerprint()
        self.page.wait_for_timeout(gap_ms)
        second = self.fingerprint()
        return second, first["content_hash"] != second["content_hash"]

    def scroll_position(self):
        try:
            return self.page.evaluate("[window.scrollX, window.scrollY]")
        except PlaywrightError:
            return [0, 0]

    def _draw_notice(self, png, text):
        from PIL import Image, ImageDraw, ImageFont
        img = Image.open(io.BytesIO(png)).convert("RGB")
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 15)
        except OSError:
            font = ImageFont.load_default()
        w = int(draw.textlength(text, font=font)) + 56
        x1, y1 = img.width - 16, 12
        x0, y0 = x1 - w, y1 + 44
        draw.rounded_rectangle([x0, y1, x1, y0], radius=10, fill="white", outline="#9aa0a6", width=1)
        ax, ay = x0 + 22, y1 + 12  # a download arrow, drawn so it doesn't depend on a font glyph
        draw.line([ax, ay, ax, ay + 14], fill="#1a73e8", width=2)
        draw.line([ax - 5, ay + 9, ax, ay + 14, ax + 5, ay + 9], fill="#1a73e8", width=2)
        draw.line([ax - 7, ay + 19, ax + 7, ay + 19], fill="#1a73e8", width=2)
        draw.text((x0 + 38, y1 + 13), text, fill="#202124", font=font)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def screenshot(self):
        png = self.page.screenshot(type="png")
        if self._notice:
            png, self._notice = self._draw_notice(png, self._notice), None
        if self.sent_size == self.viewport:
            return Shot(png, *self.viewport)
        from PIL import Image  # only needed when the viewport exceeds model limits
        img = Image.open(io.BytesIO(png)).resize(self.sent_size, Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return Shot(buf.getvalue(), *self.sent_size)

    def to_viewport(self, coordinate):
        """Scale a coordinate from screenshot space back to the real viewport."""
        x, y = coordinate
        sx = self.viewport[0] / self.sent_size[0]
        sy = self.viewport[1] / self.sent_size[1]
        return (round(x * sx), round(y * sy))

    # ---- harness-only helpers ---------------------------------------------

    def dismiss_cookie_banner(self):
        """Click a reject/decline control on a consent banner, if one is showing.

        Returns a description of what was clicked, or None. Runs in the
        harness; the model never sees the selectors used here.
        """
        frames = [self.page.main_frame] + [f for f in self.page.frames if f != self.page.main_frame]
        for frame in frames:
            for selector in COOKIE_REJECT_SELECTORS:
                try:
                    loc = frame.locator(selector).first
                    if loc.is_visible(timeout=200):
                        loc.click(timeout=2000)
                        self.wait_for_settle(network_idle_ms=1000)
                        return f"clicked {selector}"
                except PlaywrightError:
                    continue
            try:
                buttons = frame.get_by_role("button", name=COOKIE_REJECT_LABELS)
                for i in range(min(buttons.count(), 5)):
                    btn = buttons.nth(i)
                    if btn.is_visible(timeout=200):
                        label = btn.inner_text(timeout=1000).strip()
                        btn.click(timeout=2000)
                        self.wait_for_settle(network_idle_ms=1000)
                        return f"clicked button '{label}'"
            except PlaywrightError:
                continue
        return None

    def same_site(self, url, home):
        a, b = urlparse(url).hostname or "", urlparse(home).hostname or ""
        strip = lambda h: h[4:] if h.startswith("www.") else h
        return strip(a) == strip(b)

    # ---- actions ----------------------------------------------------------

    # ---- native <select> popups ----------------------------------------------
    # Headless Chromium opens a native <select> list as a separate OS-level
    # widget that page screenshots never show, so the model clicks the
    # dropdown and sees nothing happen. A person sees the list. To keep the
    # screenshot honest, a click that lands on a single-line <select> draws the
    # list where the browser would, and the next click either picks the option
    # under it (setting the value and firing input/change, as a real choice
    # does) or, anywhere else, closes it without reaching the page, as a native
    # popup does. This only shows what is already there; a select the site
    # disabled or broke stays disabled or broken.

    _OPEN_SELECT_JS = """([x, y, startAt]) => {
      // startAt set: the list is already open and is being scrolled.
      let sel;
      if (startAt !== null) {
        sel = document.querySelector('[data-ux-probe-select-open]');
        document.querySelectorAll('[data-ux-probe-select-popup]').forEach(e => e.remove());
        if (!sel) return null;
      } else {
        const hit = document.elementFromPoint(x, y);
        sel = hit && hit.closest('select');
        if (!sel || sel.disabled || sel.multiple || sel.size > 1) return null;
        sel.focus();
      }
      const r = sel.getBoundingClientRect(), cs = getComputedStyle(sel);
      const opts = [...sel.options].filter(o => !o.hidden);
      const font = parseFloat(cs.fontSize) || 13, rowH = Math.max(20, Math.round(font * 1.6));
      const below = innerHeight - r.bottom - 4, above = r.top - 4;
      const room = Math.max(below, above), maxRows = Math.max(1, Math.floor(room / rowH));
      const cur = Math.max(0, opts.findIndex(o => o.selected));
      const first = startAt !== null ? startAt : cur - Math.floor(maxRows / 2);
      const start = Math.max(0, Math.min(first, opts.length - maxRows));
      const shown = opts.slice(start, start + maxRows);
      const h = shown.length * rowH + 2;
      const top = (below >= h || below >= above) ? r.bottom + 1 : r.top - h - 1;
      const box = document.createElement('div');
      box.setAttribute('data-ux-probe-select-popup', '');
      box.style.cssText = `position:fixed;inset:auto;margin:0;padding:0;left:${r.left}px;top:${top}px;min-width:${r.width}px;` +
        `z-index:2147483647;background:#fff;border:1px solid #8a8a8a;border-radius:4px;` +
        `box-shadow:0 4px 12px rgba(0,0,0,.25);font-size:${font}px;font-family:${cs.fontFamily};` +
        `color:#111;box-sizing:border-box;overflow:hidden;`;
      shown.forEach(o => {
        const row = document.createElement('div');
        row.textContent = o.text;
        row.style.cssText = `height:${rowH}px;line-height:${rowH}px;padding:0 10px;white-space:nowrap;` +
          (o.selected ? 'background:#1a73e8;color:#fff;' : '') + (o.disabled ? 'color:#999;' : '');
        row.dataset.index = o.index;
        box.appendChild(row);
      });
      // A native list draws above everything, modal <dialog>s included. Those
      // sit in the browser's top layer, so the list must go there too.
      (sel.closest('dialog[open]') || document.body).appendChild(box);
      if (box.showPopover) { box.setAttribute('popover', 'manual'); box.showPopover(); }
      sel.setAttribute('data-ux-probe-select-open', '');
      return [...box.children].map(c => { const b = c.getBoundingClientRect();
        return {index: +c.dataset.index, text: c.textContent, disabled: sel.options[+c.dataset.index].disabled,
                left: b.left, top: b.top, right: b.right, bottom: b.bottom,
                start: start, total: opts.length}; });
    }"""

    _CLOSE_SELECT_JS = """(index) => {
      const sel = document.querySelector('[data-ux-probe-select-open]');
      document.querySelectorAll('[data-ux-probe-select-popup]').forEach(e => e.remove());
      if (!sel) return null;
      sel.removeAttribute('data-ux-probe-select-open');
      if (index === null || index === sel.selectedIndex) return sel.options[sel.selectedIndex]?.text ?? null;
      sel.selectedIndex = index;
      sel.dispatchEvent(new Event('input', {bubbles: true}));
      sel.dispatchEvent(new Event('change', {bubbles: true}));
      return sel.options[index].text;
    }"""

    def _close_select(self, index=None):
        self._select_rows = None
        try:
            return self.page.evaluate(self._CLOSE_SELECT_JS, index)
        except PlaywrightError:
            return None

    def _select_click(self, x, y):
        """Handle a plain left click while a <select> list is open or about to open.

        Returns a log note if the click was handled here, else None.
        """
        rows = getattr(self, "_select_rows", None)
        if rows:
            hit = next((r for r in rows if r["left"] <= x <= r["right"] and r["top"] <= y <= r["bottom"]), None)
            if hit and not hit["disabled"]:
                return f"chose option {self._close_select(hit['index'])!r}"
            self._close_select()
            return "closed the open dropdown list (a click outside a native list only closes it)"
        try:
            rows = self.page.evaluate(self._OPEN_SELECT_JS, [x, y, None])
        except PlaywrightError:
            rows = None
        if rows:
            self._select_rows = rows
            return f"opened a dropdown list with {len(rows)} visible options"
        return None

    def execute(self, name, args):
        """Run one computer-toolset member. Returns a dict of extra log fields.

        Raises ValueError for actions the harness can't perform.
        """
        mouse, keyboard = self.page.mouse, self.page.keyboard
        info = {}

        def modifiers(text):
            return [to_playwright_key(m) for m in (text or "").split("+") if m]

        def with_modifiers(text, fn):
            mods = modifiers(text)
            for m in mods:
                keyboard.down(m)
            try:
                fn()
            finally:
                for m in reversed(mods):
                    keyboard.up(m)

        def point(key="coordinate"):
            if args.get(key) is None:
                return self.cursor
            return self.to_viewport(args[key])

        plain_click = name == "left_click" and not args.get("text")
        rows = getattr(self, "_select_rows", None)
        if rows and name == "scroll" and args.get("scroll_direction") in ("up", "down"):
            # The wheel over an open native list scrolls the list, not the page.
            x, y = point()
            over = (min(r["left"] for r in rows) <= x <= max(r["right"] for r in rows)
                    and rows[0]["top"] <= y <= rows[-1]["bottom"])
            if over:
                row_h = max(1, rows[0]["bottom"] - rows[0]["top"])
                step = max(1, round(int(args.get("scroll_px") or 300) / row_h))
                start = rows[0]["start"] + (step if args["scroll_direction"] == "down" else -step)
                try:
                    new_rows = self.page.evaluate(self._OPEN_SELECT_JS, [x, y, start])
                except PlaywrightError:
                    new_rows = None
                if new_rows:
                    self._select_rows = new_rows
                    self.cursor = (x, y)
                    info.update(viewport_coordinates=[x, y], scroll_requested_px=int(args.get("scroll_px") or 300),
                                scroll_window_delta_px=0,
                                native_select=f"scrolled the open dropdown list to {new_rows[0]['text']!r}"
                                              f"-{new_rows[-1]['text']!r} of {new_rows[0]['total']}")
                    self.wait_for_settle()
                    return info
        if getattr(self, "_select_rows", None) and not plain_click:
            self._close_select()  # any other input closes a native list too
            info["native_select"] = "closed the open dropdown list"

        if plain_click and (note := self._select_click(*point())):
            x, y = point()
            self.cursor = (x, y)
            info["viewport_coordinates"] = [x, y]
            info["native_select"] = note
        elif name in ("left_click", "right_click", "middle_click", "double_click", "triple_click"):
            x, y = point()
            button = {"right_click": "right", "middle_click": "middle"}.get(name, "left")
            count = {"double_click": 2, "triple_click": 3}.get(name, 1)
            with_modifiers(args.get("text"), lambda: mouse.click(x, y, button=button, click_count=count))
            self.cursor = (x, y)
            info["viewport_coordinates"] = [x, y]
        elif name == "mouse_move":
            x, y = point()
            mouse.move(x, y)
            self.cursor = (x, y)
            info["viewport_coordinates"] = [x, y]
        elif name == "left_click_drag":
            sx, sy = point("start_coordinate")
            ex, ey = point()

            def drag():
                mouse.move(sx, sy)
                mouse.down()
                mouse.move(ex, ey, steps=10)
                mouse.up()
            with_modifiers(args.get("text"), drag)
            self.cursor = (ex, ey)
            info["viewport_coordinates"] = [ex, ey]
        elif name == "left_mouse_down":
            mouse.down()
        elif name == "left_mouse_up":
            mouse.up()
        elif name == "scroll":
            x, y = point()
            mouse.move(x, y)
            self.cursor = (x, y)
            # scroll_px (exact pixels) comes from JSON providers; scroll_amount from the toolset.
            amount = int(args.get("scroll_px") or int(args.get("scroll_amount") or 3) * SCROLL_PX_PER_UNIT)
            dx, dy = {"up": (0, -amount), "down": (0, amount),
                      "left": (-amount, 0), "right": (amount, 0)}[args["scroll_direction"]]
            before = self.scroll_position()
            with_modifiers(args.get("text"), lambda: mouse.wheel(dx, dy))
            self.page.wait_for_timeout(400)
            after = self.scroll_position()
            info["viewport_coordinates"] = [x, y]
            info["scroll_requested_px"] = abs(dx) + abs(dy)
            # Window scroll only; scrolling inside an inner container reads 0 here.
            info["scroll_window_delta_px"] = abs(after[0] - before[0]) + abs(after[1] - before[1])
        elif name == "type":
            # A coordinate here only records which field was typed into; JSON
            # providers send the click that focuses it as its own action.
            if args.get("coordinate") is not None:
                info["viewport_coordinates"] = list(self.to_viewport(args["coordinate"]))
            keyboard.type(args["text"], delay=20)
        elif name == "back":
            self.page.go_back(wait_until="domcontentloaded", timeout=15000)
            info["normalized_action"] = "back"
        elif name == "key":
            combo = to_playwright_key(args["text"])
            if combo.lower() in BACK_COMBOS:
                self.page.go_back(wait_until="domcontentloaded", timeout=15000)
                info["normalized_action"] = "back"
            else:
                for _ in range(int(args.get("repeat") or 1)):
                    keyboard.press(combo)
            info["playwright_key"] = combo
        elif name == "hold_key":
            combo = to_playwright_key(args["text"])
            keyboard.down(combo)
            time.sleep(min(float(args.get("duration") or 1), 10))
            keyboard.up(combo)
        elif name == "wait":
            time.sleep(min(float(args.get("duration") or 1), 10))
        elif name in ("screenshot", "cursor_position"):
            pass  # the next step sends a fresh screenshot anyway
        else:
            raise ValueError(f"unsupported action: {name}")

        self.wait_for_settle()
        if self._downloads:
            names = [d.suggested_filename for d in self._downloads]
            self._downloads.clear()
            info["downloads"] = names
            self._notice = "Downloaded " + ", ".join(names)
        return info


def state_changed(before, after, self_changing):
    """Did an action change the page? See Browser.fingerprint."""
    if before["url"] != after["url"] or before["content_length"] != after["content_length"]:
        return True
    if before.get("form_hash") != after.get("form_hash"):
        return True
    return not self_changing and before.get("content_hash") != after.get("content_hash")
