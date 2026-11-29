"""Accessibility scan of the built UI with axe-core injected via playwright (R-032/M7.3)."""

import asyncio
import json
import sys

from playwright.async_api import async_playwright

AXE_URL = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"


async def main() -> int:
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto("http://127.0.0.1:18080/", wait_until="networkidle")
        await page.add_script_tag(url=AXE_URL)
        result = await page.evaluate(
            """async () => {
                const r = await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag22aa']}});
                return {violations: r.violations.map(v => ({id: v.id, impact: v.impact, nodes: v.nodes.length, help: v.help}))};
            }"""
        )
        await browser.close()
    print(json.dumps(result, indent=1))
    return 1 if result["violations"] else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
