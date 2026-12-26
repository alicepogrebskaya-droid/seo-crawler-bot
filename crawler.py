import json
import os
from urllib.parse import quote
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from curl_cffi import requests

SITEMAP_URL = "https://fakty.ua/rss_feed/all"
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"].strip()
CHAT_ID = os.environ["CHAT_ID"].strip()
SCRAPERAPI_KEY = os.environ.get("SCRAPERAPI_KEY", "").strip()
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
  r = requests.get(SITEMAP_URL, impersonate="chrome124", timeout=20)
  root = ET.fromstring(r.content)
  urls = []
  for item in root.findall(".//item"):
    link = item.find("link")
    if link is not None and link.text:
      urls.append(link.text.strip())
  return urls


def fetch_html(url):
  r = requests.get(url, impersonate="chrome124", timeout=20)
  if r.status_code == 403 and SCRAPERAPI_KEY:
    proxy_url = f"https://api.scraperapi.com/?api_key={SCRAPERAPI_KEY}&url={quote(url, safe='')}"
    r = requests.get(proxy_url, timeout=45)
  return r


def audit_page(url):
  errors = []
  try:
    r = fetch_html(url)
    if r.status_code != 200:
      return [f"HTTP статус: <b>{r.status_code}</b>"]

    soup = BeautifulSoup(r.text, "html.parser")
    if not soup.find("h1"):
      errors.append("Отсутствует <code>H1</code>")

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

  report = []
  for url in new_urls:
    errors = audit_page(url)
    if errors:
      report.append(f"• {url}\n  " + " | ".join(errors))
    seen.add(url)

  print(f"URL из RSS: {len(urls)}, новых: {len(new_urls)}")
  save_seen(seen)

  if new_urls:
    if report:
      text = (
          f"⚠️ <b>[GitHub] Найдены ошибки ({len(report)} из"
          f" {len(new_urls)}):</b>\n\n"
          + "\n\n".join(report[:10])
      )
      if len(report) > 10:
        text += f"\n\n…и ещё {len(report) - 10} стр."
      send_telegram(text)
    else:
      send_telegram(
          "✅ <b>[GitHub] Проверка завершена</b>\nПроверено новых страниц:"
          f" {len(new_urls)}\nОшибок нет!"
      )


if __name__ == "__main__":
  main()
