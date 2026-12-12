import os, smtplib, ssl, html
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

FEEDS = {
    "TechCrunch AI": "https://techcrunch.com/category/artificial-intelligence/feed/",
    "The Verge AI": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    "MIT Tech Review AI": "https://www.technologyreview.com/topic/artificial-intelligence/feed",
}
HOURS = int(os.environ.get("HOURS", "30"))
MAX_PER_FEED = 6


def parse_feed(xml_bytes):
    root = ET.fromstring(xml_bytes)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        date = it.findtext("pubDate")
        try:
            dt = parsedate_to_datetime(date) if date else None
        except Exception:
            dt = None
        items.append((title, link, dt))
    ns = "{http://www.w3.org/2005/Atom}"
    for e in root.iter(ns + "entry"):
        title = (e.findtext(ns + "title") or "").strip()
        l = e.find(ns + "link")
        link = l.get("href") if l is not None else ""
        date = e.findtext(ns + "published") or e.findtext(ns + "updated")
        try:
            dt = datetime.fromisoformat(date.replace("Z", "+00:00")) if date else None
        except Exception:
            dt = None
        items.append((title, link, dt))
    return items


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ai-news-bot"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def collect(fetcher=fetch):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=HOURS)
    result = {}
    for name, url in FEEDS.items():
        try:
            items = parse_feed(fetcher(url))
        except Exception as ex:
            print(f"Could not read {name}: {ex}")
            continue
        fresh = []
        for title, link, dt in items:
            if dt is None:
                continue
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt >= cutoff and title and link:
                fresh.append((title, link, dt))
        fresh.sort(key=lambda x: x[2], reverse=True)
        if fresh:
            result[name] = fresh[:MAX_PER_FEED]
    return result


def build_email(news):
    today = datetime.now().strftime("%A, %d %B %Y")
    if not news:
        text = "No new AI news in the last day. See you tomorrow!"
        return text, f"<p>{text}</p>"
    text_lines, html_parts = [f"AI News - {today}", ""], [f"<h2>AI News - {today}</h2>"]
    for source, items in news.items():
        text_lines.append(source.upper())
        html_parts.append(f"<h3>{html.escape(source)}</h3><ul>")
        for title, link, _ in items:
            text_lines.append(f"- {title}\n  {link}")
            html_parts.append(f'<li><a href="{html.escape(link)}">{html.escape(title)}</a></li>')
        html_parts.append("</ul>")
        text_lines.append("")
    return "\n".join(text_lines), "".join(html_parts)


def send_email(text, html_body):
    sender = os.environ["GMAIL_ADDRESS"].strip()
    password = os.environ["GMAIL_APP_PASSWORD"].replace(" ", "").strip()
    to = os.environ.get("TO_ADDRESS") or sender
    recipients = [x.strip() for x in to.split(",") if x.strip()]
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Your daily AI news"
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(text, "plain"))
    msg.attach(MIMEText(html_body, "html"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as s:
        s.login(sender, password)
        s.sendmail(sender, recipients, msg.as_string())
    print("Email sent to", ", ".join(recipients))


if __name__ == "__main__":
    news = collect()
    text, html_body = build_email(news)
    print(text)
    send_email(text, html_body)
