import asyncio
import os
from dotenv import load_dotenv
from playwright.async_api import async_playwright
from supabase import create_client

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("SUPABASE_URL ve SUPABASE_KEY .env dosyasında tanımlı olmalıdır.")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

PROXY_SERVER = os.getenv("PROXY_SERVER")
PROXY_USERNAME = os.getenv("PROXY_USERNAME")
PROXY_PASSWORD = os.getenv("PROXY_PASSWORD")


def build_proxy_config():
    if not PROXY_SERVER:
        return None
    proxy = {"server": PROXY_SERVER}
    if PROXY_USERNAME:
        proxy["username"] = PROXY_USERNAME
    if PROXY_PASSWORD:
        proxy["password"] = PROXY_PASSWORD
    return proxy


async def scrape_and_save(target_url: str):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        proxy_config = build_proxy_config()
        context = await browser.new_context(proxy=proxy_config) if proxy_config else await browser.new_context()
        page = await context.new_page()

        try:
            print(f"Bağlanılıyor: {target_url}")
            await page.goto(target_url, wait_until="domcontentloaded", timeout=60000)

            job_title = await page.title()
            job_data = {
                "baslik": job_title,
                "firma": "Belirlenecek",
                "konum": "Türkiye",
                "url": target_url,
            }

            response = supabase.table("is_ilanlari").insert(job_data).execute()
            print("Veri başarıyla kaydedildi:", response.data)

        except Exception as e:
            print("Hata oluştu:", e)
        finally:
            await browser.close()


async def main():
    urls = [
        "https://www.kariyer.net/is-ilanlari",
    ]
    for url in urls:
        await scrape_and_save(url)
        await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(main())