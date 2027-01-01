"""Smoke test for the live app: opens it in a headless browser and checks that it renders.

Usage: python scripts/smoke_test.py <app-url> [screenshot-path]

Uses only the bundled sample data: no upload, no AI call, no API key.
Exits 0 when the page shows the title, the delay view and the weekly summary with no
error box; exits 1 otherwise and saves a screenshot.
"""

import sys
import time

from playwright.sync_api import sync_playwright

REQUIRED_TEXT = ["AI Ops Tracker", "Delay view", "Repeat problems by location", "Root causes", "Week ending"]
ERROR_SELECTORS = ["[data-testid='stException']", "[data-testid='stAlertContentError']"]
WAKE_BUTTON = "Yes, get this app back up"
TIMEOUT_S = 300


def page_text(page) -> str:
    """Text of the page and every frame (Streamlit Cloud shows the app inside an iframe)."""
    parts = []
    for frame in page.frames:
        try:
            parts.append(frame.inner_text("body", timeout=2000))
        except Exception:
            pass
    return "\n".join(parts)


def find_errors(page) -> list[str]:
    found = []
    for frame in page.frames:
        for sel in ERROR_SELECTORS:
            try:
                for el in frame.query_selector_all(sel):
                    found.append(el.inner_text()[:300])
            except Exception:
                pass
    return found


def main(url: str, shot: str) -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 1000})
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        deadline = time.time() + TIMEOUT_S
        missing = REQUIRED_TEXT
        woke = False
        while time.time() < deadline:
            text = page_text(page)
            if not woke and WAKE_BUTTON in text:
                for frame in page.frames:
                    try:
                        frame.get_by_text(WAKE_BUTTON).click(timeout=3000)
                        woke = True
                        print("App was asleep; clicked the wake-up button.")
                        break
                    except Exception:
                        pass
            missing = [t for t in REQUIRED_TEXT if t not in text]
            errors = find_errors(page)
            if errors:
                page.screenshot(path=shot, full_page=True)
                print("FAIL: the app shows an error:\n" + "\n---\n".join(errors))
                return 1
            if not missing:
                print("PASS: the app loaded and shows " + ", ".join(REQUIRED_TEXT) + ".")
                return 0
            time.sleep(5)
        page.screenshot(path=shot, full_page=True)
        print(f"FAIL: after {TIMEOUT_S} s the page still lacks: " + ", ".join(missing))
        return 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "smoke_failure.png"))
