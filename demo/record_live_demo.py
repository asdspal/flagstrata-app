"""Record the 3 live 1080p demo clips (including true simultaneous side-by-side variant vs control).

Outputs:
  demo/clips/D1_side_by_side.mp4      (1920x1080, variant left vs control right, simultaneous race)
  demo/clips/D2_refusals.mp4          (1920x1080, POST_EXPOSURE_COVARIATE + UNKNOWN_METRIC)
  demo/clips/D3_flagsmith_results.mp4 (1920x1080, meta compiler-vs-text-to-sql + hillstrom cross-check)
  demo/demo_video.mp4                 (all 3 demo clips concatenated)
  demo/presentation.mp4               (updated with 00_intro_story prepended)
"""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
CLIPS = ROOT / "demo" / "clips"
APP = "http://127.0.0.1:18080"
FLAGSMITH = "http://localhost:8000"


def env(key: str) -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    raise KeyError(key)


def to_mp4(src: Path, dst: Path, extra_vf: str | None = None) -> None:
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src)]
    if extra_vf:
        cmd += ["-vf", extra_vf]
    cmd += ["-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "fast", str(dst)]
    subprocess.run(cmd, check=True)


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return float(out)


async def inject_banner(page, label: str, bg: str, fg: str) -> None:
    await page.evaluate(
        """([label, bg, fg]) => {
            const bar = document.createElement('div');
            bar.textContent = label;
            Object.assign(bar.style, {
                position: 'sticky',
                top: '0',
                zIndex: '9999',
                background: bg,
                color: fg,
                fontFamily: '"IBM Plex Mono", monospace',
                fontSize: '14px',
                fontWeight: '700',
                letterSpacing: '0.09em',
                textTransform: 'uppercase',
                padding: '10px 20px',
                textAlign: 'center',
                borderBottom: '2px solid rgba(27,22,14,0.18)',
            });
            document.body.prepend(bar);
        }""",
        [label, bg, fg],
    )


async def record_d1_side_by_side(browser) -> Path:
    print("recording D1: side-by-side variant vs control (simultaneous)...", flush=True)
    tmp_l = CLIPS / "_tmp_d1_l"
    tmp_r = CLIPS / "_tmp_d1_r"
    tmp_l.mkdir(parents=True, exist_ok=True)
    tmp_r.mkdir(parents=True, exist_ok=True)

    ctx_l = await browser.new_context(
        viewport={"width": 960, "height": 1080},
        record_video_dir=str(tmp_l),
        record_video_size={"width": 960, "height": 1080},
    )
    ctx_r = await browser.new_context(
        viewport={"width": 960, "height": 1080},
        record_video_dir=str(tmp_r),
        record_video_size={"width": 960, "height": 1080},
    )
    page_l = await ctx_l.new_page()
    page_r = await ctx_r.new_page()

    await asyncio.gather(
        page_l.goto(f"{APP}/?identity=demo-presenter", wait_until="networkidle"),
        page_r.goto(f"{APP}/?identity=demo-contrast", wait_until="networkidle"),
    )
    await asyncio.gather(
        inject_banner(page_l, "VARIANT ARM · SEMANTIC-PLAN COMPILER (sql_compiler_mode = variant)", "#B0410C", "#FCFBF6"),
        inject_banner(page_r, "CONTROL ARM · RAW TEXT-TO-SQL (sql_compiler_mode = control)", "#A3271B", "#FCFBF6"),
    )
    await asyncio.sleep(2.5)

    # Select identical question & submit simultaneously
    q_sel = 'button[data-q="What was the visit rate in the mens arm?"]'
    await asyncio.gather(page_l.click(q_sel), page_r.click(q_sel))
    await asyncio.sleep(0.8)
    await asyncio.gather(page_l.click('button[type="submit"]'), page_r.click('button[type="submit"]'))

    async def watch_left():
        await page_l.wait_for_selector("#state-success:not([hidden])", timeout=60_000)
        await asyncio.sleep(3.5)
        # Smooth scroll to showcase the SQL + audit badge while control is still spinning
        for _ in range(10):
            await page_l.mouse.wheel(0, 70)
            await asyncio.sleep(0.25)
        await asyncio.sleep(4.0)
        # Scroll back up so the 17.6% estimate sits cleanly beside control's final state
        await page_l.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")

    async def watch_right():
        await page_r.wait_for_selector("#state-error:not([hidden]), #state-success:not([hidden]), #state-refusal:not([hidden])", timeout=90_000)

    await asyncio.gather(watch_left(), watch_right())
    await asyncio.sleep(4.0)
    await asyncio.gather(
        page_l.screenshot(path=str(CLIPS / "D1_left_frame.png")),
        page_r.screenshot(path=str(CLIPS / "D1_right_frame.png")),
    )

    vid_l, vid_r = page_l.video, page_r.video
    await asyncio.gather(ctx_l.close(), ctx_r.close())
    webm_l = Path(await vid_l.path())
    webm_r = Path(await vid_r.path())

    # Composite side-by-side with exact 1920x1080 and subtle center divider; pad shorter stream by cloning last frame
    dur = max(probe_duration(webm_l), probe_duration(webm_r))
    out = CLIPS / "D1_side_by_side.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(webm_l),
            "-i", str(webm_r),
            "-filter_complex",
            f"[0:v]fps=30,tpad=stop_mode=clone:stop_duration=10,trim=duration={dur:.2f},setpts=PTS-STARTPTS[l];"
            f"[1:v]fps=30,tpad=stop_mode=clone:stop_duration=10,trim=duration={dur:.2f},setpts=PTS-STARTPTS[r];"
            f"[l][r]hstack=inputs=2,drawbox=x=959:y=0:w=2:h=1080:color=0xA79F8A:t=fill[v]",
            "-map", "[v]",
            "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "fast",
            str(out),
        ],
        check=True,
    )
    # Grab composite verification frame 2s before end
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, dur - 2.0):.2f}", "-i", str(out), "-frames:v", "1", str(CLIPS / "D1_composite_frame.png")],
        check=True,
    )
    webm_l.unlink(missing_ok=True)
    webm_r.unlink(missing_ok=True)
    tmp_l.rmdir()
    tmp_r.rmdir()
    print(f"rendered {out.name} ({dur:.1f}s)", flush=True)
    return out


async def record_d2_refusals(browser) -> Path:
    print("recording D2: live refusals (POST_EXPOSURE_COVARIATE + UNKNOWN_METRIC)...", flush=True)
    tmp = CLIPS / "_tmp_d2"
    tmp.mkdir(parents=True, exist_ok=True)
    ctx = await browser.new_context(
        viewport={"width": 1920, "height": 1080},
        record_video_dir=str(tmp),
        record_video_size={"width": 1920, "height": 1080},
    )
    page = await ctx.new_page()
    await page.goto(f"{APP}/?identity=demo-presenter", wait_until="networkidle")
    await asyncio.sleep(2.0)

    # 1. Collider trap refusal
    await page.click('button[data-q="Among visitors, what was the purchase rate in the mens arm?"]')
    await asyncio.sleep(1.2)
    await page.click('button[type="submit"]')
    await page.wait_for_selector("#state-refusal:not([hidden])", timeout=60_000)
    await asyncio.sleep(5.0)
    await page.screenshot(path=str(CLIPS / "D2_collider_frame.png"))

    # 2. Unknown metric refusal
    await page.click('button[data-q="What was the clickthrough rate in the mens arm?"]')
    await asyncio.sleep(1.2)
    await page.click('button[type="submit"]')
    await page.wait_for_selector("#state-refusal:not([hidden])", timeout=60_000)
    await asyncio.sleep(4.5)
    await page.screenshot(path=str(CLIPS / "D2_unknown_frame.png"))

    vid = page.video
    await ctx.close()
    webm = Path(await vid.path())
    out = CLIPS / "D2_refusals.mp4"
    to_mp4(webm, out)
    webm.unlink(missing_ok=True)
    tmp.rmdir()
    print(f"rendered {out.name} ({probe_duration(out):.1f}s)", flush=True)
    return out


async def record_d3_flagsmith(browser) -> Path:
    print("recording D3: Flagsmith results pages (meta + hillstrom cross-check)...", flush=True)
    tmp = CLIPS / "_tmp_d3"
    tmp.mkdir(parents=True, exist_ok=True)

    # Log in first in a separate unrecorded page so login screen isn't in the clip!
    ctx = await browser.new_context(viewport={"width": 1920, "height": 1080})
    login_page = await ctx.new_page()
    await login_page.goto(FLAGSMITH, wait_until="domcontentloaded")
    await asyncio.sleep(3.0)
    await login_page.wait_for_selector('input[type="email"], input[name="email"]', timeout=10_000)
    await login_page.fill('input[type="email"], input[name="email"]', env("FLAGSMITH_ADMIN_EMAIL"))
    await login_page.fill('input[type="password"], input[name="password"]', env("FLAGSMITH_ADMIN_PASSWORD"))
    await login_page.click('button[type="submit"]')
    await asyncio.sleep(4.0)
    state = await ctx.storage_state()
    await ctx.close()

    # Now open recorded context already authenticated
    rec_ctx = await browser.new_context(
        viewport={"width": 1920, "height": 1080},
        storage_state=state,
        record_video_dir=str(tmp),
        record_video_size={"width": 1920, "height": 1080},
    )
    page = await rec_ctx.new_page()
    meta_url = f"{FLAGSMITH}/project/1/environment/{env('FLAGSMITH_META_ENV_KEY')}/experiments/1"
    await page.goto(meta_url, wait_until="domcontentloaded")
    await asyncio.sleep(10.0)
    await page.screenshot(path=str(CLIPS / "D3_meta_frame.png"))

    for _ in range(8):
        await page.mouse.wheel(0, 75)
        await asyncio.sleep(0.25)
    await asyncio.sleep(6.0)

    # Brief dataset ground-truth cross-check
    hill_url = f"{FLAGSMITH}/project/1/environment/{env('FLAGSMITH_HILLSTROM_ENV_KEY')}/experiments/2"
    await page.goto(hill_url, wait_until="domcontentloaded")
    await asyncio.sleep(10.0)
    await page.screenshot(path=str(CLIPS / "D3_hillstrom_frame.png"))

    vid = page.video
    await rec_ctx.close()
    webm = Path(await vid.path())
    out = CLIPS / "D3_flagsmith_results.mp4"
    to_mp4(webm, out)
    webm.unlink(missing_ok=True)
    tmp.rmdir()
    print(f"rendered {out.name} ({probe_duration(out):.1f}s)", flush=True)
    return out


def concat_mp4s(inputs: list[Path], out: Path) -> None:
    lst = CLIPS / "_concat.txt"
    lst.write_text("\n".join(f"file '{p.name}'" for p in inputs) + "\n", encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out)],
        check=True,
    )
    lst.unlink(missing_ok=True)


async def main() -> None:
    CLIPS.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        d1 = await record_d1_side_by_side(browser)
        d2 = await record_d2_refusals(browser)
        d3 = await record_d3_flagsmith(browser)
        await browser.close()

    # 1. Combined demo video (all 3 live clips)
    demo_out = ROOT / "demo" / "demo_video.mp4"
    concat_mp4s([d1, d2, d3], demo_out)
    print(f"combined demo -> {demo_out} ({probe_duration(demo_out):.1f}s)", flush=True)

    # 2. Combined presentation video (new kinetic intro + 5 slides)
    pres_clips = [
        CLIPS / "00_intro_story.mp4",
        CLIPS / "01_hook.mp4",
        CLIPS / "02_architecture.mp4",
        CLIPS / "03_causal_refusal.mp4",
        CLIPS / "04_results.mp4",
        CLIPS / "05_closing.mp4",
    ]
    pres_out = ROOT / "demo" / "presentation.mp4"
    concat_mp4s(pres_clips, pres_out)
    print(f"combined presentation -> {pres_out} ({probe_duration(pres_out):.1f}s)", flush=True)

    # 3. Pre-interleaved silent master cut (ready for voiceover or tweaking in Shotcut/Kdenlive)
    interleaved = [
        CLIPS / "00_intro_story.mp4",
        CLIPS / "02_architecture.mp4",
        d1,
        CLIPS / "03_causal_refusal.mp4",
        d2,
        d3,
        CLIPS / "04_results.mp4",
        CLIPS / "05_closing.mp4",
    ]
    master_out = ROOT / "demo" / "interleaved_silent.mp4"
    concat_mp4s(interleaved, master_out)
    print(f"interleaved master -> {master_out} ({probe_duration(master_out):.1f}s)", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
