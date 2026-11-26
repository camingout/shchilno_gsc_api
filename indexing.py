import csv
import os
import sys

from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from common import load_sent, sitemap_urls

KEY_FILE = os.environ.get("KEY_FILE", "key.json")
DAILY_QUOTA = int(os.environ.get("DAILY_QUOTA", "200"))
METHOD = os.environ.get("METHOD", "URL_UPDATED")
ENDPOINT = "https://indexing.googleapis.com/v3/urlNotifications:publish"
SCOPES = ["https://www.googleapis.com/auth/indexing"]


def main():
    skip = load_sent()
    urls = sitemap_urls()
    print(f"У sitemap {len(urls)} URL, пропускаю як вже в індексі: {len(skip)}")
    urls = [u for u in urls if u not in skip]
    if not urls:
        print("Немає URL для надсилання")
        return
    if len(urls) > DAILY_QUOTA:
        print(f"Квота {DAILY_QUOTA}/день, беру перші {DAILY_QUOTA}")
        urls = urls[:DAILY_QUOTA]

    creds = service_account.Credentials.from_service_account_file(KEY_FILE, scopes=SCOPES)
    session = AuthorizedSession(creds)

    ok = failed = 0
    with open("logs.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(["URL", "METHOD", "STATUS_CODE", "ERROR_MESSAGE", "ERROR_STATUS"])
        for url in urls:
            r = session.post(ENDPOINT, json={"url": url, "type": METHOD})
            row = [url, METHOD, r.status_code]
            if r.status_code == 200:
                ok += 1
            else:
                failed += 1
                try:
                    err = r.json()["error"]
                    row += [err.get("message"), err.get("status")]
                except Exception:
                    row += ["API response parse error", r.text[:200]]
            writer.writerow(row)
<<<<<<< HEAD
            if r.status_code == 429:
                print("Квота вичерпана (429), зупиняюсь")
=======
            if r.status_code == 200:
                with open(SENT_FILE, "a", encoding="utf-8") as sf:
                    sf.write(url + "\n")
            elif r.status_code == 429:
                print("Квота вичерпана, зупиняюсь")
>>>>>>> f19878ff1c0504da243724b552a682f35b3bef32
                break

    print(f"Успішно надіслано {ok} з {len(urls)}, помилок: {failed}. Деталі в logs.csv")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
