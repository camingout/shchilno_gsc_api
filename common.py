import gzip
import os
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import requests

SITEMAP_URL = os.environ.get("SITEMAP_URL", "https://shchilno.pp.ua/sitemap.xml")
URL_FILTER = os.environ.get("URL_FILTER", "")  # напр. "/product/"
SITE_HOST = urlparse(SITEMAP_URL).netloc
# Файл із проіндексованими URL — окремий для кожного сайту: indexed/<домен>.txt
SENT_FILE = os.environ.get("INDEXED_FILE") or f"indexed/{SITE_HOST}.txt"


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
    locs = [el.text.strip() for el in root.iter()
            if el.tag.split("}")[-1] == "loc" and el.text]
    if tag == "sitemapindex":
        urls = []
        for child in locs:
            urls += collect_urls(child, seen)
        return urls
    return locs


def sitemap_urls():
    urls = [u for u in collect_urls(SITEMAP_URL)
            if u.startswith("http") and URL_FILTER in u]
    return list(dict.fromkeys(urls))


def load_sent():
    if not os.path.exists(SENT_FILE):
        return set()
    with open(SENT_FILE, encoding="utf-8") as f:
        return {line.strip() for line in f if line.strip()}
