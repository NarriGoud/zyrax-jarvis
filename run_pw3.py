
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto("http://127.0.0.1:31351/page1")
        await page.click("text=Go Page 2")
        content = await page.content()
        if "PAGE TWO REACHED" in content:
            print("PHASE3_OK")
        else:
            print("CONTENT:", content)
        await browser.close()

asyncio.run(main())
