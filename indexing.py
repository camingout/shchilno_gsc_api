import csv
import gzip
import os
import sys
import xml.etree.ElementTree as ET

import requests
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

KEY_FILE = os.environ.get("KEY_FILE", "key.json")
SITEMAP_URL = os.environ.get("SITEMAP_URL", "https://shchilno.pp.ua/sitemap.xml")
URL_FILTER = os.environ.get("URL_FILTER", "")  # напр. "/product/" — лише ці сторінки
DAILY_QUOTA = int(os.environ.get("DAILY_QUOTA", "200"))
METHOD = os.environ.get("METHOD", "URL_UPDATED")
SENT_FILE = "sent_urls.txt"  # URL, на які API вже відповів 200
ENDPOINT = "https://indexing.googleapis.com/v3/urlNotifications:publish"
SCOPES = ["https://www.googleapis.com/auth/indexing"]


def fetch_xml(url):
    r = requests.get(url, timeout=30, headers={"User-Agent": "sitemap-indexer/1.0"})
    r.raise_for_status()
    data = r.content
    if url.endswith(".gz") or data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return ET.fromstring(data)


def collect_urls(sitemap_url, seen=None):
    """Рекурсивно читає sitemap і sitemap index."""
    seen = seen if seen is not None else set()
    if sitemap_url in seen:
        return []
    seen.add(sitemap_url)
    root = fetch_xml(sitemap_url)
    tag = root.tag.split("}")[-1]
    locs = [el.text.strip() for el in root.iter() if el.tag.split("}")[-1] == "loc" and el.text]
    if tag == "sitemapindex":
        urls = []
        for child in locs:
            urls += collect_urls(child, seen)
        return urls
    return locs


def load_sent():
    if not os.path.exists(SENT_FILE):
        return set()
    with open(SENT_FILE, encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}


def main():
    sent = load_sent()
    urls = collect_urls(SITEMAP_URL)
    urls = [u for u in urls if u.startswith("http") and URL_FILTER in u]
    urls = list(dict.fromkeys(urls))
    print(f"У sitemap знайдено {len(urls)} URL, вже надіслано раніше: {len(sent)}")
    urls = [u for u in urls if u not in sent]
    if not urls:
        print("Усі URL вже надіслані, нічого робити")
        return
    if len(urls) > DAILY_QUOTA:
        print(f"Квота {DAILY_QUOTA}/день, беру перші {DAILY_QUOTA}")
        urls = urls[:DAILY_QUOTA]

    creds = service_account.Credentials.from_service_account_file(KEY_FILE, scopes=SCOPES)
    session = AuthorizedSession(creds)

    failed = 0
    with open("logs.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(["URL", "METHOD", "STATUS_CODE", "ERROR_MESSAGE", "ERROR_STATUS"])
        for url in urls:
            r = session.post(ENDPOINT, json={"url": url, "type": METHOD})
            row = [url, METHOD, r.status_code]
            if r.status_code != 200:
                failed += 1
                try:
                    err = r.json()["error"]
                    row += [err.get("message"), err.get("status")]
                except Exception:
                    row += ["API response parse error", r.text[:200]]
            writer.writerow(row)
<<<<<<< HEAD
            if r.status_code == 200:
                with open(SENT_FILE, "a", encoding="utf-8") as sf:
                    sf.write(url + "\n")
            elif r.status_code == 429:
=======
            if r.status_code == 429:
>>>>>>> 5c3576eaf49bd1d30353c5786548d75bdb6d8e44
                print("Квота вичерпана, зупиняюсь")
                break

    print(f"Надіслано {len(urls)} URL, помилок: {failed}. Деталі в logs.csv")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
