"""Watch the IELTS booking page and send a Telegram message when a new date appears."""
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://ieltsregistration.britishcouncil.org/ors/find-test?country=DZ&location={}&examType=ac&examFormat=cd"
PAGES = {"قسنطينة": BASE.format(12128), "الجزائر": BASE.format(3298)}
NONE_TEXT = "no test dates found"
TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
MANUAL = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
STATE = Path("state.json")

MONTHS = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
          r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?|janvier|f[ée]vrier|mars|"
          r"avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre)")
DATE = re.compile(
    rf"\b(?:\d{{1,2}}\s+{MONTHS}\s+20\d\d|{MONTHS}\s+\d{{1,2}},?\s+20\d\d|\d{{1,2}}/\d{{1,2}}/20\d\d)\b",
    re.IGNORECASE,
)


def send(text):
    data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": text[:4000]}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data, timeout=30)


def read_page(url):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url, timeout=90_000)
        page.wait_for_timeout(15_000)  # let JavaScript load the dates
        text = "\n".join(frame.inner_text("body") for frame in page.frames
                         if frame.query_selector("body"))
        browser.close()
    return text


def main():
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    report = []
    for city, url in PAGES.items():
        try:
            text = read_page(url)
        except Exception as error:  # one city failing must not stop the other
            report.append(f"{city}: الصفحة ما تحلتش")
            print(city, error)
            continue
        print("DEBUG", city, len(text), " ".join(text.split())[:1500])
        if NONE_TEXT in text.lower():
            state[city] = []
            report.append(f"{city}: ما كاين حتى موعد")
            continue
        found = sorted(set(DATE.findall(text)))
        if not found:  # blocked or changed page: not proof that dates opened
            report.append(f"{city}: ما قدرتش نقرا الصفحة")
            continue
        new = [d for d in found if d not in state.get(city, [])]
        if new:
            send(f"مواعيد IELTS في {city}:\n" + "\n".join(new) + f"\n{url}")
        state[city] = found
        report.append(f"{city}: {len(found)} تواريخ")

    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    if MANUAL:
        send("السكريبت يخدم.\n" + "\n".join(report))
    print("\n".join(report))


if __name__ == "__main__":
    main()
