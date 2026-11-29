"""Render the 5 motion-design presentation scenes to crisp 1080p MP4 clips + combined presentation.mp4."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
SLIDES_URL = (ROOT / "demo" / "slides.html").as_uri()
CLIPS_DIR = ROOT / "demo" / "clips"

SCENES = [
    (1, "01_hook", 18),
    (2, "02_architecture", 20),
    (3, "03_causal_refusal", 16),
    (4, "04_results", 18),
    (5, "05_closing", 13),
]


async def render_scene(browser, num: int, slug: str, duration_s: int) -> Path:
    tmp_dir = CLIPS_DIR / f"_tmp_{slug}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    ctx = await browser.new_context(
        viewport={"width": 1920, "height": 1080},
        record_video_dir=str(tmp_dir),
        record_video_size={"width": 1920, "height": 1080},
    )
    page = await ctx.new_page()
    await page.goto(f"{SLIDES_URL}?scene={num}", wait_until="load")
    await page.wait_for_timeout(duration_s * 1000)
    # Grab a verification keyframe near the settled state (60% in)
    await page.screenshot(path=str(CLIPS_DIR / f"{slug}_frame.png"))
    video = page.video
    await ctx.close()
    webm_path = Path(await video.path())

    mp4_path = CLIPS_DIR / f"{slug}.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(webm_path),
            "-t",
            str(duration_s),
            "-r",
            "30",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "18",
            "-preset",
            "fast",
            str(mp4_path),
        ],
        check=True,
    )
    webm_path.unlink(missing_ok=True)
    try:
        tmp_dir.rmdir()
    except OSError:
        pass
    print(f"rendered {mp4_path.name} ({duration_s}s)")
    return mp4_path


async def main() -> None:
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    rendered: list[Path] = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for num, slug, dur in SCENES:
            rendered.append(await render_scene(browser, num, slug, dur))
        await browser.close()

    concat_list = CLIPS_DIR / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.name}'" for p in rendered) + "\n", encoding="utf-8")
    combined = ROOT / "demo" / "presentation.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(combined),
        ],
        check=True,
    )
    concat_list.unlink(missing_ok=True)
    print(f"combined -> {combined} ({sum(s[2] for s in SCENES)}s)")


if __name__ == "__main__":
    asyncio.run(main())
