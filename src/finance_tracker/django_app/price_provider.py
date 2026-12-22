"""Frankfurter reference rates (FR-055, DEC-052): fetch and validate only; no ORM, settings or logging.

A request carries two currency codes and two dates, never owner data.
"""

from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
import http.client
import json
from queue import Empty, SimpleQueue
from threading import Thread
from time import monotonic
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .account_rules import MAX_QUANTITY, SUPPORTED_CURRENCIES

RATES_URL = "https://api.frankfurter.dev/v2/rates"
GOLD = "XAU"
TIMEOUT_SECONDS = 3
MAX_BYTES = 64 * 1024
GRAMS_PER_TROY_OUNCE = Decimal("31.1034768")
PRICE_STEP = Decimal("1e-8")


class PriceProviderError(Exception):
    """One fixed text: no URL, answer or underlying error may reach a page or log."""
    def __init__(self):
        super().__init__("Price provider answer is unavailable or invalid.")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # urllib then raises HTTPError for the 3xx status


def _reject(*args):
    raise ValueError("invalid answer")


def _download(url):
    request = Request(url, headers={"User-Agent": "price-client/1.0"})
    deadline = monotonic() + TIMEOUT_SECONDS
    body = b""
    # Ends an abandoned thread whose answer body keeps trickling in; the caller has its own limit.
    with build_opener(_NoRedirect).open(request, timeout=TIMEOUT_SECONDS) as response:
        if response.status != 200:
            _reject()
        while chunk := response.read1(MAX_BYTES + 1 - len(body)):
            body += chunk
            if len(body) > MAX_BYTES or monotonic() > deadline:
                _reject()
    return body


def _download_in_time(url):
    """Wall-clock limit for the whole call: urllib limits single waits, not names, headers or chunk framing.

    A Python thread cannot be stopped, so a late one is left behind and its result dropped with the queue.
    """
    results = SimpleQueue()

    def run():
        try:
            results.put(_download(url))
        except Exception as error:  # handed over: the caller sorts expected faults from defects
            results.put(error)

    Thread(target=run, name="price-download", daemon=True).start()
    result = results.get(timeout=TIMEOUT_SECONDS)
    if isinstance(result, Exception):
        raise result
    return result


def _parse(body, base, quote, start, end):
    rows = json.loads(body, parse_float=Decimal, parse_int=Decimal, parse_constant=_reject)
    if type(rows) is not list:
        _reject()
    rates = {}
    for row in rows:
        if type(row) is not dict or row.get("base") != base or row.get("quote") != quote:
            _reject()
        text, rate = row.get("date"), row.get("rate")
        if type(text) is not str or type(rate) is not Decimal or not rate.is_finite() or rate <= 0:
            _reject()
        day = date.fromisoformat(text)
        # fromisoformat also reads 20261214 and 2026-W51-1.
        if day.isoformat() != text or not start <= day <= end or day in rates:
            _reject()
        rates[day] = rate
    return rates


def fetch_rates(base, quote, start, end):
    """Rates of one unit of base in quote by date; dates without a rate are absent. Any fault refuses the answer."""
    if base not in (GOLD, *SUPPORTED_CURRENCIES) or quote not in SUPPORTED_CURRENCIES or base == quote:
        raise PriceProviderError
    query = urlencode({"base": base, "quotes": quote, "from": start.isoformat(), "to": end.isoformat()})
    try:
        return _parse(_download_in_time(f"{RATES_URL}?{query}"), base, quote, start, end)
    # OSError covers URLError, HTTPError, TLS and timeouts; ArithmeticError and RecursionError (a RuntimeError) hostile JSON.
    # Empty is the wall-clock limit; RuntimeError also a thread that cannot start.
    except (Empty, OSError, http.client.HTTPException, ValueError, ArithmeticError, RuntimeError):
        raise PriceProviderError from None


def unit_price(asset_kind, rate):
    """Price of one gram of gold (from the troy-ounce rate) or one currency unit, half-even to 8 decimals."""
    try:
        with localcontext() as context:
            context.prec = 80
            exact = rate / GRAMS_PER_TROY_OUNCE if asset_kind == "gold" else rate
            price = exact.quantize(PRICE_STEP, rounding=ROUND_HALF_EVEN)
    except ArithmeticError:
        raise PriceProviderError from None
    if not 0 < price < MAX_QUANTITY:
        raise PriceProviderError
    return price
