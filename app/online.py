import os
from datetime import datetime, timezone
from urllib.parse import urlparse, quote as urlquote, urljoin
import httpx


ALLOWED_HOSTS = {
    "reuters.com", "www.reuters.com",
    "bbc.com", "www.bbc.com",
    "apnews.com", "www.apnews.com",
    "sec.gov", "www.sec.gov",
    "eia.gov", "www.eia.gov",
    "iea.org", "www.iea.org",
    "worldbank.org", "www.worldbank.org",
    "imf.org", "www.imf.org",
    "fred.stlouisfed.org",
}
MAX_SOURCE_BYTES = 5_000_000
MAX_REDIRECTS = 3


def _allowed(url: str) -> bool:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError:
        return False

    if parsed.scheme != "https" or not host:
        return False
    if parsed.username or parsed.password:
        return False
    if port not in (None, 443):
        return False

    return host in ALLOWED_HOSTS or any(host.endswith("." + allowed) for allowed in ALLOWED_HOSTS)


def fetch_public_source(url: str) -> dict:
    current = url
    redirects = 0
    timeout = httpx.Timeout(12.0, connect=5.0)

    while True:
        if not _allowed(current):
            raise ValueError("URL or redirect target is not on the PROMBARJIN HTTPS source allowlist.")

        with httpx.Client(
            timeout=timeout,
            follow_redirects=False,
            headers={"User-Agent": "PROMBARJIN/1.0"},
        ) as client:
            response = client.get(current)

        if response.status_code in {301, 302, 303, 307, 308}:
            if redirects >= MAX_REDIRECTS:
                raise ValueError("Source exceeded the maximum permitted redirect count.")
            location = response.headers.get("location")
            if not location:
                raise ValueError("Source returned a redirect without a Location header.")
            current = urljoin(str(response.url), location)
            redirects += 1
            continue

        response.raise_for_status()
        if len(response.content) > MAX_SOURCE_BYTES:
            raise ValueError("Source response exceeded the 5 MB safety limit.")

        return {
            "url": str(response.url),
            "status_code": response.status_code,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "redirect_count": redirects,
            "content": response.text[:30000],
        }


def quote(symbol: str) -> dict:
    """Return a no-key market quote from Yahoo Finance's chart endpoint."""
    symbol = symbol.strip().upper()
    if not symbol:
        return {"status": "error", "message": "Symbol is required."}

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urlquote(symbol, safe='')}"
    params = {
        "range": "1d",
        "interval": "1m",
        "includePrePost": "true",
        "events": "div,splits",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Android; PROMBARJIN/1.0)",
        "Accept": "application/json",
    }
    with httpx.Client(timeout=10, follow_redirects=False, headers=headers) as client:
        response = client.get(url, params=params)
        response.raise_for_status()
        payload = response.json()

    result = (payload.get("chart") or {}).get("result") or []
    if not result:
        error = (payload.get("chart") or {}).get("error") or {}
        return {
            "status": "error",
            "provider": "Yahoo Finance",
            "symbol": symbol,
            "message": error.get("description") or "No quote data returned.",
        }

    meta = result[0].get("meta") or {}
    price = meta.get("regularMarketPrice")
    if price is None:
        price = meta.get("previousClose")

    return {
        "status": "ok" if price is not None else "error",
        "provider": "Yahoo Finance",
        "symbol": symbol,
        "price": price,
        "currency": meta.get("currency"),
        "exchange": meta.get("exchangeName"),
        "market_state": meta.get("marketState"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "raw": meta,
    }
