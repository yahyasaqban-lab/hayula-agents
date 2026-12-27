"""Thread-safe Playwright browser runtime backing browser-automation and computer-use."""

from __future__ import annotations

import atexit
import json
import os
import queue
import threading
import time
import urllib.parse
import weakref
from pathlib import Path
from typing import Any, Callable

DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; HayulaAgents/3.2)"
DEFAULT_VIEWPORT = {"width": 1280, "height": 800}
DEFAULT_TIMEOUT_MS = 30000

_ACTIVE_SESSIONS: "weakref.WeakSet[PlaywrightSession]" = weakref.WeakSet()


def _cleanup_all_sessions() -> None:
    for sess in list(_ACTIVE_SESSIONS):
        try:
            sess.close()
        except Exception:
            pass


atexit.register(_cleanup_all_sessions)


class BrowserError(RuntimeError):
    """Raised when a Playwright browser action fails or Playwright is unavailable."""


def playwright_available() -> bool:
    try:
        import playwright.sync_api  # noqa: F401

        return True
    except ImportError:
        return False


def validate_url(url: str) -> str:
    url = str(url or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise BrowserError("Only http:// and https:// URLs with a valid host are allowed.")
    return url


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n… [truncated {len(text) - limit} characters]"


_SNAPSHOT_JS = """() => {
  const clean = (s, max = 120) => (s || '').replace(/\\s+/g, ' ').trim().slice(0, max);
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const st = window.getComputedStyle(el);
    return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none';
  };
  const cssHint = (el) => {
    const tid = el.getAttribute('data-testid');
    if (tid) return `[data-testid="${tid}"]`;
    if (el.id) return `#${el.id}`;
    const name = el.getAttribute('name');
    if (name) return `${el.tagName.toLowerCase()}[name="${name}"]`;
    const aria = el.getAttribute('aria-label');
    if (aria) return `${el.tagName.toLowerCase()}[aria-label="${aria.replace(/"/g, '\\\\"')}"]`;
    return el.tagName.toLowerCase();
  };
  const items = [];
  const sel = 'a[href], button, input, textarea, select, [role="button"], [role="link"], [role="textbox"]';
  for (const el of document.querySelectorAll(sel)) {
    if (items.length >= 60) break;
    if (!visible(el)) continue;
    const tag = el.tagName.toLowerCase();
    const entry = {
      tag,
      selector: cssHint(el),
      text: clean(el.innerText || el.value || el.getAttribute('placeholder') || el.getAttribute('aria-label') || '', 80),
    };
    if (tag === 'input') entry.type = el.getAttribute('type') || 'text';
    if (tag === 'a') entry.href = clean(el.getAttribute('href') || '', 120);
    items.push(entry);
  }
  const headings = Array.from(document.querySelectorAll('h1, h2, h3'))
    .filter(visible)
    .slice(0, 20)
    .map(h => `${h.tagName.toLowerCase()}: ${clean(h.innerText, 120)}`);
  return {
    title: document.title || '',
    url: window.location.href,
    headings,
    interactive: items,
    text_excerpt: clean(document.body ? document.body.innerText : '', 2500),
  };
}"""


class PlaywrightSession:
    """Dedicated-thread Playwright Chromium session safe across worker threads.

    Playwright's sync API binds greenlets to the thread that created them.
    Running all operations on a single lazy worker thread lets agents call
    browser actions safely from ThreadPoolExecutor or streaming worker threads.
    """

    def __init__(
        self,
        resolve_path: Callable[[str], Path],
        *,
        user_agent: str = DEFAULT_USER_AGENT,
        headless: bool | None = None,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        viewport: dict[str, int] | None = None,
        screenshot_dir: str = ".hayula_screenshots",
    ):
        self._resolve_path = resolve_path
        self.user_agent = user_agent
        if headless is None:
            env_headless = os.environ.get("HAYULA_BROWSER_HEADLESS", "1").strip().lower()
            headless = env_headless not in ("0", "false", "no")
        self.headless = bool(headless)
        self.timeout_ms = max(1000, min(int(timeout_ms), 120000))
        self.viewport = dict(viewport or DEFAULT_VIEWPORT)
        self.screenshot_dir = screenshot_dir

        self._lock = threading.Lock()
        self._req_q: queue.Queue | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._last_url = ""
        self._last_title = ""
        _ACTIVE_SESSIONS.add(self)

    @property
    def active(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    def _ensure_worker(self) -> None:
        with self._lock:
            if self.active:
                return
            if not playwright_available():
                raise BrowserError(
                    "Playwright is not installed. Install it with: "
                    "pip install 'hayula-agents[browser]' && playwright install chromium"
                )
            req_q: queue.Queue = queue.Queue()
            ready_ev = threading.Event()
            init_err: list[BaseException] = []

            def _worker() -> None:
                from playwright.sync_api import sync_playwright

                pw = None
                browser = None
                context = None
                page = None
                try:
                    pw = sync_playwright().start()
                    browser = pw.chromium.launch(headless=self.headless)
                    context = browser.new_context(
                        user_agent=self.user_agent,
                        viewport=self.viewport,
                    )
                    page = context.new_page()
                    page.set_default_timeout(self.timeout_ms)
                except BaseException as exc:
                    init_err.append(exc)
                    for obj in (context, browser):
                        try:
                            if obj is not None:
                                obj.close()
                        except Exception:
                            pass
                    try:
                        if pw is not None:
                            pw.stop()
                    except Exception:
                        pass
                    ready_ev.set()
                    return

                ready_ev.set()
                try:
                    while True:
                        item = req_q.get()
                        if item is None:
                            break
                        fn, res_q = item
                        try:
                            res_q.put((True, fn(page)))
                        except BaseException as exc:
                            res_q.put((False, exc))
                finally:
                    for obj in (page, context, browser):
                        try:
                            if obj is not None:
                                obj.close()
                        except Exception:
                            pass
                    try:
                        if pw is not None:
                            pw.stop()
                    except Exception:
                        pass

            th = threading.Thread(target=_worker, name="hayula-playwright", daemon=True)
            th.start()
            ready_ev.wait(timeout=30.0)
            if init_err:
                raise BrowserError(
                    f"Failed to launch Playwright Chromium: {init_err[0]}. "
                    "Ensure Chromium is installed via `playwright install chromium`."
                )
            if not th.is_alive():
                raise BrowserError("Playwright browser worker exited unexpectedly during startup.")
            self._req_q = req_q
            self._thread = th
            self._running = True

    def _run_on_page(self, fn: Callable[[Any], Any]) -> Any:
        self._ensure_worker()
        assert self._req_q is not None
        res_q: queue.Queue = queue.Queue(maxsize=1)
        self._req_q.put((fn, res_q))
        ok, payload = res_q.get()
        if not ok:
            if isinstance(payload, BrowserError):
                raise payload
            raise BrowserError(f"{type(payload).__name__}: {payload}")
        return payload

    def close(self) -> str:
        with self._lock:
            req_q = self._req_q
            th = self._thread
            self._req_q = None
            self._thread = None
            self._running = False
            self._last_url = ""
            self._last_title = ""
        if req_q is not None:
            try:
                req_q.put(None)
            except Exception:
                pass
        if th is not None and th.is_alive():
            th.join(timeout=5.0)
        return "Browser session closed."

    def status(self) -> dict[str, Any]:
        return {
            "playwright_installed": playwright_available(),
            "active": self.active,
            "headless": self.headless,
            "viewport": self.viewport,
            "url": self._last_url,
            "title": self._last_title,
        }

    def execute(self, action: str, **kwargs: Any) -> str:
        act = str(action or "").strip().lower()
        if not act:
            raise BrowserError("Missing required 'action'.")

        if act == "status":
            return json.dumps(self.status(), ensure_ascii=False, indent=1)
        if act == "close":
            return self.close()

        timeout_ms = max(500, min(int(kwargs.get("timeout_ms") or self.timeout_ms), 120000))
        max_chars = max(200, min(int(kwargs.get("max_chars") or 15000), 100000))

        if act in ("navigate", "goto", "open"):
            url = validate_url(kwargs.get("url", ""))
            wait_until = str(kwargs.get("wait_until") or "domcontentloaded")
            if wait_until not in ("load", "domcontentloaded", "networkidle", "commit"):
                wait_until = "domcontentloaded"

            def _goto(page):
                resp = page.goto(url, wait_until=wait_until, timeout=timeout_ms)
                page.wait_for_timeout(300)
                status_code = resp.status if resp is not None else None
                title = page.title() or ""
                cur_url = page.url
                text = page.inner_text("body") if page.locator("body").count() else ""
                self._last_url = cur_url
                self._last_title = title
                header = f"# {title}\nURL: {cur_url}"
                if status_code is not None:
                    header += f" (HTTP {status_code})"
                return _clip(f"{header}\n\n{text.strip()}", max_chars)

            return self._run_on_page(_goto)

        if act == "snapshot":
            def _snap(page):
                data = page.evaluate(_SNAPSHOT_JS)
                self._last_url = data.get("url", "")
                self._last_title = data.get("title", "")
                return _clip(json.dumps(data, ensure_ascii=False, indent=1), max_chars)

            return self._run_on_page(_snap)

        if act == "text":
            selector = str(kwargs.get("selector") or "body")

            def _text(page):
                loc = page.locator(selector).first
                loc.wait_for(state="attached", timeout=timeout_ms)
                title = page.title() or ""
                self._last_url = page.url
                self._last_title = title
                return _clip(loc.inner_text(timeout=timeout_ms), max_chars)

            return self._run_on_page(_text)

        if act == "click":
            selector = str(kwargs.get("selector") or "").strip()
            if not selector:
                raise BrowserError("click requires 'selector'.")

            def _click(page):
                page.locator(selector).first.click(timeout=timeout_ms)
                page.wait_for_timeout(200)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return f"Clicked {selector!r}. Current page: {self._last_title!r} ({self._last_url})"

            return self._run_on_page(_click)

        if act == "fill":
            selector = str(kwargs.get("selector") or "").strip()
            value = str(kwargs.get("value") if kwargs.get("value") is not None else "")
            if not selector:
                raise BrowserError("fill requires 'selector'.")

            def _fill(page):
                page.locator(selector).first.fill(value, timeout=timeout_ms)
                return f"Filled {selector!r} ({len(value)} chars)."

            return self._run_on_page(_fill)

        if act == "type":
            selector = str(kwargs.get("selector") or "").strip()
            value = str(kwargs.get("value") if kwargs.get("value") is not None else "")
            if not selector:
                raise BrowserError("type requires 'selector'.")

            def _type(page):
                page.locator(selector).first.press_sequentially(value, timeout=timeout_ms)
                return f"Typed into {selector!r} ({len(value)} chars)."

            return self._run_on_page(_type)

        if act == "press":
            key = str(kwargs.get("key") or kwargs.get("value") or "").strip()
            selector = str(kwargs.get("selector") or "").strip()
            if not key:
                raise BrowserError("press requires 'key' (e.g. 'Enter', 'Tab', 'Escape').")

            def _press(page):
                if selector:
                    page.locator(selector).first.press(key, timeout=timeout_ms)
                else:
                    page.keyboard.press(key)
                page.wait_for_timeout(150)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return f"Pressed {key!r}. Current URL: {self._last_url}"

            return self._run_on_page(_press)

        if act == "select":
            selector = str(kwargs.get("selector") or "").strip()
            value = str(kwargs.get("value") if kwargs.get("value") is not None else "")
            if not selector:
                raise BrowserError("select requires 'selector' and 'value'.")

            def _select(page):
                chosen = page.locator(selector).first.select_option(value, timeout=timeout_ms)
                return f"Selected {chosen} in {selector!r}."

            return self._run_on_page(_select)

        if act == "wait_for":
            selector = str(kwargs.get("selector") or "").strip()
            state = str(kwargs.get("state") or "visible")
            if state not in ("attached", "detached", "visible", "hidden"):
                state = "visible"

            def _wait(page):
                if selector:
                    page.locator(selector).first.wait_for(state=state, timeout=timeout_ms)
                    return f"Selector {selector!r} reached state {state!r}."
                page.wait_for_load_state("networkidle", timeout=timeout_ms)
                return f"Page reached networkidle at {page.url}"

            return self._run_on_page(_wait)

        if act == "scroll":
            direction = str(kwargs.get("direction") or "down").strip().lower()
            amount = max(50, min(int(kwargs.get("amount") or 600), 10000))

            def _scroll(page):
                if direction == "top":
                    page.evaluate("window.scrollTo(0, 0)")
                elif direction == "bottom":
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                elif direction == "up":
                    page.evaluate(f"window.scrollBy(0, -{amount})")
                else:
                    page.evaluate(f"window.scrollBy(0, {amount})")
                pos = page.evaluate("() => ({x: window.scrollX, y: window.scrollY, h: document.body.scrollHeight})")
                return f"Scrolled {direction}. Position: y={pos['y']}/{pos['h']}"

            return self._run_on_page(_scroll)

        if act == "screenshot":
            raw_path = str(kwargs.get("path") or "").strip()
            full_page = bool(kwargs.get("full_page", False))
            url = str(kwargs.get("url") or "").strip()
            if not raw_path:
                raw_path = f"{self.screenshot_dir}/shot-{int(time.time() * 1000)}.png"
            target = self._resolve_path(raw_path)
            if target.suffix.lower() not in (".png", ".jpg", ".jpeg"):
                target = target.with_suffix(".png")
            target.parent.mkdir(parents=True, exist_ok=True)

            def _shot(page):
                if url:
                    safe_url = validate_url(url)
                    page.goto(safe_url, wait_until="domcontentloaded", timeout=timeout_ms)
                    page.wait_for_timeout(300)
                page.screenshot(path=str(target), full_page=full_page, timeout=timeout_ms)
                self._last_url = page.url
                self._last_title = page.title() or ""
                size = target.stat().st_size
                return json.dumps({
                    "path": str(target),
                    "bytes": size,
                    "url": self._last_url,
                    "title": self._last_title,
                    "full_page": full_page,
                }, ensure_ascii=False)

            return self._run_on_page(_shot)

        if act == "eval_js":
            script = str(kwargs.get("script") or kwargs.get("value") or "").strip()
            if not script:
                raise BrowserError("eval_js requires 'script'.")

            def _eval(page):
                val = page.evaluate(script)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return _clip(json.dumps(val, ensure_ascii=False, default=str), max_chars)

            return self._run_on_page(_eval)

        if act in ("back", "forward", "reload"):
            def _nav(page):
                if act == "back":
                    page.go_back(timeout=timeout_ms)
                elif act == "forward":
                    page.go_forward(timeout=timeout_ms)
                else:
                    page.reload(timeout=timeout_ms)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return f"{act}: {self._last_title!r} ({self._last_url})"

            return self._run_on_page(_nav)

        raise BrowserError(
            f"Unknown browser action {action!r}. Supported: navigate, snapshot, text, click, fill, "
            "type, press, select, wait_for, scroll, screenshot, eval_js, back, forward, reload, status, close."
        )
