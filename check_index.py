"""Перевіряє через URL Inspection API, які URL з sitemap вже в індексі Google,
і дописує їх у sent_urls.txt (щоб indexing.py їх не надсилав)."""
import csv
import os
import sys
import time

from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from common import SENT_FILE, SITE_HOST, load_sent, sitemap_urls

KEY_FILE = os.environ.get("KEY_FILE", "key.json")
# Точно так, як property називається в Search Console:
# "https://shchilno.pp.ua/" (URL-prefix) або "sc-domain:shchilno.pp.ua" (Domain)
GSC_PROPERTY = os.environ.get("GSC_PROPERTY") or f"https://{SITE_HOST}/"
AUTO_ADD = os.environ.get("AUTO_ADD", "true").lower() == "true"
ENDPOINT = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


def main():
    known = load_sent()
    urls = [u for u in sitemap_urls() if u not in known]
    print(f"До перевірки: {len(urls)} URL (вже у {SENT_FILE}: {len(known)})")
    if not urls:
        return

    creds = service_account.Credentials.from_service_account_file(KEY_FILE, scopes=SCOPES)
    session = AuthorizedSession(creds)

    indexed, errors = [], 0
    with open("index_report.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["URL", "VERDICT", "COVERAGE_STATE", "LAST_CRAWL", "GOOGLE_CANONICAL"])
        for url in urls:
            r = session.post(ENDPOINT, json={"inspectionUrl": url, "siteUrl": GSC_PROPERTY})
            if r.status_code != 200:
                errors += 1
                msg = r.text[:200].replace("\n", " ")
                w.writerow([url, f"ERROR {r.status_code}", msg, "", ""])
                if r.status_code == 429:
                    print("Квота URL Inspection вичерпана, зупиняюсь")
                    break
                continue
            res = r.json().get("inspectionResult", {}).get("indexStatusResult", {})
            verdict = res.get("verdict", "")
            w.writerow([url, verdict, res.get("coverageState", ""),
                        res.get("lastCrawlTime", ""), res.get("googleCanonical", "")])
            if verdict == "PASS":
                indexed.append(url)
            time.sleep(0.3)  # ліміт 600 запитів/хв

    print(f"В індексі: {indexed.__len__()} з {len(urls)}, помилок: {errors}. Звіт: index_report.csv")
    if AUTO_ADD and indexed:
        os.makedirs(os.path.dirname(SENT_FILE) or ".", exist_ok=True)
        with open(SENT_FILE, "a", encoding="utf-8") as sf:
            for u in indexed:
                sf.write(u + "\n")
        print(f"Дописано в {SENT_FILE}: {len(indexed)}")
    if errors and not indexed and errors == len(urls):
        sys.exit(1)


if __name__ == "__main__":
    main()
