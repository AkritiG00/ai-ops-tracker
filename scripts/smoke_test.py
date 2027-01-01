"""Smoke test for the live app: opens it in a headless browser and checks that it renders.

Usage: python scripts/smoke_test.py <app-url> [screenshot-path] [--shots DIR]

With --shots DIR, a passing run also saves app_top.png and app_full.png in DIR (for the README).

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


def main(url: str, shot: str, shots_dir: str | None = None) -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        # A tall window so the whole app fits inside Streamlit Cloud's full-height frame.
        page = browser.new_page(viewport={"width": 1400, "height": 4200 if shots_dir else 1000})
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
                if shots_dir:
                    import os

                    os.makedirs(shots_dir, exist_ok=True)
                    time.sleep(5)  # let charts finish drawing
                    page.screenshot(path=os.path.join(shots_dir, "app_full.png"))
                    page.screenshot(path=os.path.join(shots_dir, "app_top.png"),
                                    clip={"x": 0, "y": 0, "width": 1400, "height": 1100})
                    print(f"Saved screenshots in {shots_dir}.")
                return 0
            time.sleep(5)
        page.screenshot(path=shot, full_page=True)
        print(f"FAIL: after {TIMEOUT_S} s the page still lacks: " + ", ".join(missing))
        return 1


if __name__ == "__main__":
    args = sys.argv[1:]
    shots = None
    if "--shots" in args:
        i = args.index("--shots")
        shots = args[i + 1]
        del args[i : i + 2]
    if not args:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(args[0], args[1] if len(args) > 1 else "smoke_failure.png", shots))
