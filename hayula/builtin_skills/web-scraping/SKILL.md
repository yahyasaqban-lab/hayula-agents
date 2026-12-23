---
name: web-scraping
description: Extract structured data from public web pages politely with rate limits and clean parsing.
---

# Web Scraping Workflow

1. **Check APIs/Feeds First:** Prefer official APIs, RSS/Atom, or JSON endpoints over HTML scraping.
2. **Polite Requests:** Respect `robots.txt`, set a clear `User-Agent`, and use rate limiting + retries with backoff.
3. **Clean Output:** Parse with `BeautifulSoup`/`lxml` or Playwright and export structured JSON/CSV/Markdown.
