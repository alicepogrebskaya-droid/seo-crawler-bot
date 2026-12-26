import os
import json
import xml.etree.ElementTree as ET
from curl_cffi import requests
from bs4 import BeautifulSoup

SITEMAP_URL = "https://fakty.ua/rss_feed/all"
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
SEEN_FILE = "seen_urls.json"
MAX_URLS = 20

def send_telegram(text):
  url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
  payload = {
      "chat_id": CHAT_ID,
      "text": text,
      "parse_mode": "HTML",
      "disable_web_page_preview": True,
  }
  r = requests.post(url, json=payload)
  print("Telegram status:", r.status_code, r.text)

def load_seen():
    if os.path.exists(SEEN_FILE):
        with open(SEEN_FILE, "r") as f:
            return set(json.load(f))
    return set()

def save_seen(seen):
    with open(SEEN_FILE, "w") as f:
        json.dump(list(seen)[-500:], f)

def fetch_rss_urls():
    r = requests.get(SITEMAP_URL, impersonate="chrome", timeout=15)
    if r.status_code != 200:
        send_telegram(f"🚨 <b>[GitHub] Недоступен RSS:</b> {SITEMAP_URL}\nКод: {r.status_code}")
        return []
    root = ET.fromstring(r.content)
    return [item.findtext("link").strip() for item in root.findall(".//item") if item.findtext("link")]

def audit_page(url):
    errors = []
    try:
        r = requests.get(url, impersonate="chrome", allow_redirects=False, timeout=15)
        if r.status_code != 200:
            return [f"HTTP статус: <b>{r.status_code}</b>"]

        soup = BeautifulSoup(r.text, "lxml")

        title = soup.find("title")
        if not title or not title.text.strip():
            errors.append("Отсутствует или пустой <code>&lt;title&gt;</code>")

        h1 = soup.find("h1")
        if not h1 or not h1.text.strip():
            errors.append("Отсутствует или пустой <code>&lt;h1&gt;</code>")

        robots = soup.find("meta", attrs={"name": "robots"})
        if robots and "noindex" in robots.get("content", "").lower():
            errors.append("Обнаружен тег <b>noindex</b>!")

        canonical = soup.find("link", rel="canonical")
        if not canonical or not canonical.get("href"):
            errors.append("Отсутствует <code>canonical</code>")

    except Exception as e:
        errors.append(f"Сбой запроса: {e}")
    return errors

def main():
    seen = load_seen()
    urls = fetch_rss_urls()
    new_urls = [u for u in urls if u not in seen][:MAX_URLS]

    for url in new_urls:
        errors = audit_page(url)
        if errors:
            msg = f"⚠️ <b>[GitHub] Ошибка на странице:</b>\n{url}\n• " + "\n• ".join(errors)
            send_telegram(msg)
        seen.add(url)
    print(f"URL из RSS: {len(urls)}, новых: {len(new_urls)}")
    save_seen(seen)
    if new_urls:
        send_telegram(f"✅ <b>[GitHub] Проверка завершена</b>\nПроверено новых страниц: {len(new_urls)}")

if __name__ == "__main__":
    main()
