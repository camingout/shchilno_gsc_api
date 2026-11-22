import csv
import json
import os
import re
import sys
import tempfile
import time
from typing import List, Optional, Set, Tuple

import httplib2
from oauth2client.service_account import ServiceAccountCredentials


class GoogleIndexationAPI:
    API_SCOPES = ["https://www.googleapis.com/auth/indexing"]
    API_ENDPOINT = "https://indexing.googleapis.com/v3/urlNotifications:publish"
    DAILY_QUOTA = 200

    def __init__(self, key_file: str, urls_list: str):
        """
        :param key_file: шлях до JSON-файлу сервісного акаунта Google
        :param urls_list: шлях до TXT-файлу зі списком URL
        """
        self.key_file = key_file
        self.urls_list = urls_list

    @staticmethod
    def choose_mode() -> str:
        """
        Обирає режим роботи:
        '1' — SAFE MODE (один домен)
        '2' — PRO MODE (кілька доменів)
        """
        mode = os.environ.get("GSC_MODE", "2").strip()
        if mode not in ("1", "2"):
            print(f"Некоректне значення GSC_MODE='{mode}', використовується '2' (PRO MODE).")
            mode = "2"
        print("Обраний режим:", mode)
        return mode

    @staticmethod
    def get_domain() -> str:
        """Отримує та нормалізує домен із GSC_TARGET_DOMAIN (для SAFE MODE)."""
        domain = os.environ.get("GSC_TARGET_DOMAIN", "").strip()
        if not domain:
            raise ValueError("Для режиму '1' (SAFE MODE) необхідно задати змінну оточення GSC_TARGET_DOMAIN.")
        stripped_domain = re.sub(r"(https?://)|(www\.)|/(.*)", "", domain)
        print("Цільовий домен:", stripped_domain)
        return stripped_domain

    @staticmethod
    def choose_method() -> str:
        """Обирає метод Google Indexing API: URL_UPDATED або URL_DELETED."""
        method_choice = os.environ.get("GSC_METHOD", "1").strip()
        if method_choice in ("2", "URL_DELETED"):
            method = "URL_DELETED"
        else:
            method = "URL_UPDATED"
        print("Обраний метод:", method)
        return method

    @staticmethod
    def get_domains(urls: List[str]) -> Set[str]:
        """Витягує базові адреси (схема + хост) зі списку URL."""
        domains = set()
        for url in urls:
            domain = re.sub(r"(.*://)?([^/?]+).*", r"\1\2", url)
            domains.add(domain)
        return domains

    def get_urls(self, mode: str) -> Tuple[List[str], Set[str]]:
        """Зчитує URL з файлу, очищає дублікати й фільтрує за режимом та квотою 200."""
        if not os.path.exists(self.urls_list):
            raise FileNotFoundError(f"Файл зі списком URL не знайдено: {self.urls_list}")

        target_domain = self.get_domain() if mode == "1" else ""
        if mode != "1":
            print("Обрано PRO MODE (усі валідні http/https URL).")

        raw_urls: List[str] = []
        with open(self.urls_list, "r", encoding="utf-8") as f:
            for line in f:
                cleaned = line.strip()
                if cleaned and not cleaned.startswith("#"):
                    raw_urls.append(cleaned)

        domains = self.get_domains(raw_urls)

        # Видаляємо дублікати зі збереженням порядку
        unique_urls = list(dict.fromkeys(raw_urls))

        if mode == "2":
            filtered_urls = [u for u in unique_urls if u.startswith(("http://", "https://"))]
        else:
            filtered_urls = [
                u for u in unique_urls
                if u.startswith(("http://", "https://")) and target_domain in u
            ]

        if not filtered_urls:
            raise ValueError("Після фільтрації не залишилося жодного валідного URL для відправки.")

        if len(filtered_urls) > self.DAILY_QUOTA:
            print(
                f"Квота Google Indexing API — {self.DAILY_QUOTA} запитів на день. "
                f"У списку знайдено {len(filtered_urls)} URL."
            )
            auto_confirm = os.environ.get("GSC_AUTO_CONFIRM_QUOTA", "true").strip().lower()
            if auto_confirm not in ("1", "true", "yes"):
                print("Відправку зупинено через GSC_AUTO_CONFIRM_QUOTA.")
                sys.exit(0)

            final_urls = filtered_urls[: self.DAILY_QUOTA]
            left_urls = filtered_urls[self.DAILY_QUOTA :]

            with open("not_send_urls.txt", "w", encoding="utf-8") as log:
                for item in left_urls:
                    log.write(f"{item}\n")

            print(
                f"У поточний запуск візьмемо {len(final_urls)} URL. "
                f"Залишок ({len(left_urls)} URL) збережено у not_send_urls.txt."
            )
        else:
            final_urls = filtered_urls

        return final_urls, domains

    def parse_json_key(self, domains: Set[str], mode: str) -> None:
        """Перевіряє валідність JSON-ключа та виводить інформацію про домени й service account."""
        with open(self.key_file, "r", encoding="utf-8") as f:
            key_data = json.load(f)

        client_email = key_data.get("client_email", "невідомо")
        print(f"Service account: {client_email}")
        if mode == "2":
            print("Домени у списку:", sorted(domains))

    def single_request_index(self, url: str, method: str, http: httplib2.Http) -> List:
        """Відправляє один запит до Google Indexing API."""
        payload = json.dumps({"url": url, "type": method})
        headers = {"Content-Type": "application/json"}
        response, content = http.request(
            self.API_ENDPOINT,
            method="POST",
            body=payload,
            headers=headers,
        )
        return [url, method, int(response.status), content]

    @staticmethod
    def parse_response(content: bytes) -> List[str]:
        """Розбирає відповідь із помилкою від Google API."""
        try:
            json_line = json.loads(content.decode("utf-8", errors="replace"))
            err = json_line.get("error", {})
            return [
                str(err.get("message", "Невідома помилка")),
                str(err.get("status", "UNKNOWN")),
            ]
        except Exception as exc:
            return ["API response parse error", str(exc)]

    def indexation_worker(self) -> None:
        """Основний цикл підготовки даних, відправки запитів та запису логів у logs.csv."""
        mode = self.choose_mode()
        urls, domains = self.get_urls(mode)
        self.parse_json_key(domains, mode)
        method = self.choose_method()

        credentials = ServiceAccountCredentials.from_json_keyfile_name(
            self.key_file,
            scopes=self.API_SCOPES,
        )
        http = credentials.authorize(httplib2.Http(timeout=20))

        print(f"Починаємо відправку {len(urls)} URL...")
        success_count = 0
        error_count = 0

        with open("logs.csv", "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t")
            writer.writerow(["URL", "METHOD", "STATUS_CODE", "ERROR_MESSAGE", "ERROR_STATUS"])

            for idx, url in enumerate(urls, start=1):
                try:
                    result = self.single_request_index(url, method, http)
                    status_code = result[2]
                    row = result[:3]

                    if status_code == 200:
                        success_count += 1
                        print(f"[{idx}/{len(urls)}] 200 OK: {url}")
                    else:
                        error_count += 1
                        err_msg, err_status = self.parse_response(result[3])
                        row.extend([err_msg, err_status])
                        print(f"[{idx}/{len(urls)}] {status_code} ERR: {url} -> {err_msg}")

                    writer.writerow(row)
                except Exception as exc:
                    error_count += 1
                    print(f"[{idx}/{len(urls)}] EXC: {url} -> {exc} ({type(exc).__name__})")
                    writer.writerow([url, method, "EXC", str(exc), type(exc).__name__])

                if idx < len(urls):
                    time.sleep(0.3)

        print(
            f"\nГотово! Оброблено {len(urls)} URL (успішно: {success_count}, помилок: {error_count}). "
            f"Логи збережено у logs.csv."
        )

        if len(urls) > 0 and success_count == 0:
            sys.exit(1)


def resolve_key_file() -> Tuple[str, Optional[str]]:
    """
    Повертає (шлях_до_json_ключа, тимчасовий_файл_або_None).
    У GitHub Actions бере ключ зі змінної GSC_CREDENTIALS_JSON.
    """
    raw_json = os.environ.get("GSC_CREDENTIALS_JSON", "").strip()
    if raw_json:
        tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(json.loads(raw_json), tmp)
        tmp.close()
        return tmp.name, tmp.name

    default_key = os.environ.get("GSC_KEY_FILE", "parabolic-braid-231120-cca33ad54355.json")
    if not os.path.exists(default_key):
        raise FileNotFoundError(
            f"Не знайдено JSON-ключ '{default_key}' і не задано змінну GSC_CREDENTIALS_JSON."
        )
    return default_key, None


def main() -> None:
    urls_file = os.environ.get("GSC_URLS_FILE", "urls_shchilno.txt")
    key_path, temp_path = resolve_key_file()
    try:
        indexer = GoogleIndexationAPI(key_file=key_path, urls_list=urls_file)
        indexer.indexation_worker()
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


if __name__ == "__main__":
    main()
