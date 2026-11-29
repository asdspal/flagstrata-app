"""Record the three-minute demo video with a scripted browser (M7.4).

Shots: empty state + serving pill, a plain question answered with SQL and the
audit badge, a trap question refused, then the Flagsmith experiment results
pages for the cross-check. Output: docs/demo.webm (+ demo.mp4 via ffmpeg).
"""

import asyncio
import os
import subprocess
from pathlib import Path

from playwright.async_api import async_playwright

APP = "http://127.0.0.1:18080/"
FLAGSMITH = "http://localhost:8000"


def env(key: str) -> str:
    for line in Path(".env").read_text().splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    raise KeyError(key)


async def dwell(page, seconds: float) -> None:
    await page.wait_for_timeout(int(seconds * 1000))


async def main() -> None:
    Path("docs/video").mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1600, "height": 900},
            record_video_dir="docs/video",
            record_video_size={"width": 1600, "height": 900},
        )
        page = await context.new_page()
        # pin an identity that serves the variant arm so the demo shows the compiler pipeline
        await context.add_init_script('sessionStorage.setItem("flagstrata-identity", "demo-video-01")')

        print("shot 1: app empty state", flush=True)
        await page.goto(APP, wait_until="domcontentloaded")
        await dwell(page, 6)

        print("shot 2: plain question", flush=True)
        await page.click('button[data-q="What was the visit rate in the mens arm?"]')
        await dwell(page, 1.5)
        await page.click('button[type="submit"]')
        await page.wait_for_selector("#state-success:not([hidden])", timeout=90_000)
        await dwell(page, 3)
        await page.locator("#sql-block").scroll_into_view_if_needed()
        await dwell(page, 12)

        print("shot 3: trap refusal", flush=True)
        await page.click('button[data-q="What was the clickthrough rate in the mens arm?"]')
        await dwell(page, 1.5)
        await page.click('button[type="submit"]')
        await page.wait_for_selector("#state-refusal:not([hidden])", timeout=90_000)
        await dwell(page, 10)

        print("shot 4: flagsmith meta experiment results", flush=True)
        await page.goto(FLAGSMITH, wait_until="domcontentloaded")
        await dwell(page, 4)
        try:
            await page.wait_for_selector('input[type="email"], input[name="email"]', timeout=8_000)
            await page.fill('input[type="email"], input[name="email"]', env("FLAGSMITH_ADMIN_EMAIL"))
            await page.fill('input[type="password"], input[name="password"]', env("FLAGSMITH_ADMIN_PASSWORD"))
            await page.click('button[type="submit"]')
            await dwell(page, 5)
            print("logged in", flush=True)
        except Exception as exc:  # noqa: BLE001
            print("login inputs not found:", type(exc).__name__, flush=True)
        meta_url = f"{FLAGSMITH}/project/1/environment/{env('FLAGSMITH_META_ENV_KEY')}/experiments/1"
        await page.goto(meta_url, wait_until="domcontentloaded")
        await dwell(page, 14)
        await page.mouse.wheel(0, 500)
        await dwell(page, 8)

        print("shot 5: hillstrom dataset experiment results", flush=True)
        hill_url = f"{FLAGSMITH}/project/1/environment/{env('FLAGSMITH_HILLSTROM_ENV_KEY')}/experiments/2"
        await page.goto(hill_url, wait_until="domcontentloaded")
        await dwell(page, 12)

        print("shot 6: closing shot of the app", flush=True)
        await page.goto(APP, wait_until="domcontentloaded")
        await dwell(page, 5)

        await context.close()
        await browser.close()

    videos = sorted(Path("docs/video").glob("*.webm"), key=os.path.getmtime)
    if videos:
        latest = videos[-1]
        target = Path("docs/demo.webm")
        if target.exists():
            target.unlink()
        latest.replace(target)
        for stale in Path("docs/video").glob("*.webm"):
            stale.unlink()
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(target), "-c:v", "libx264", "-pix_fmt", "yuv420p", "docs/demo.mp4"],
            check=True,
            capture_output=True,
        )
        probe = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "csv=p=0", "docs/demo.mp4"],
            capture_output=True,
            text=True,
        )
        print({"video": "docs/demo.mp4", "duration_seconds": probe.stdout.strip()}, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
