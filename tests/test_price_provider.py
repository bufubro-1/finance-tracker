"""TASK-010 part a: provider adapter against canned answers (TC-079). No request leaves this machine."""

from datetime import date
from decimal import Decimal
from email.message import Message
import http.client
import io
import json
import socket
import ssl
import threading
import time
from urllib.request import HTTPSHandler
from urllib.response import addinfourl

import pytest

from finance_tracker.django_app import price_provider
from finance_tracker.django_app.price_provider import PriceProviderError, fetch_rates, unit_price

START, END = date(2026, 12, 14), date(2026, 12, 21)
D = Decimal


@pytest.fixture(autouse=True)
def no_socket(monkeypatch):
    """Only the loopback tests connect; attempts are checked afterwards, where the adapter cannot hide them."""
    connect, refused = socket.socket.connect, []
    def guarded(self, address):
        if address[0] == "127.0.0.1":
            return connect(self, address)
        refused.append(address)
        raise OSError("refused by the test")
    monkeypatch.setattr(socket.socket, "connect", guarded)
    yield
    assert refused == []


@pytest.fixture
def answer(monkeypatch):
    """Replace only the HTTPS transport; the adapter's own opener, redirect and error rules stay in place."""
    requests = []

    def use(body=b"[]", status=200, headers=(), error=None):
        def https_open(handler, request):
            requests.append(request)
            if error is not None:
                raise error
            message = Message()
            for name, value in headers:
                message[name] = value
            response = addinfourl(io.BytesIO(body), message, request.full_url, status)
            response.msg = "synthetic"
            return response
        monkeypatch.setattr(HTTPSHandler, "https_open", https_open)
        return requests
    return use


def row(day="2026-12-14", rate="187067", base='"XAU"', quote='"TRY"'):
    return f'{{"date":"{day}","base":{base},"quote":{quote},"rate":{rate}}}'


def rows(*items):
    return ("[" + ",".join(items) + "]").encode()


def fetch():
    return fetch_rates("XAU", "TRY", START, END)


def fails():
    with pytest.raises(PriceProviderError) as caught:
        fetch()
    error = caught.value
    assert str(error) == str(PriceProviderError())  # one fixed text, whatever went wrong
    assert "http" not in str(error).lower() and "frankfurter" not in str(error).lower()
    assert error.__cause__ is None and error.__suppress_context__


def test_exact_rates_and_a_request_that_carries_only_codes_and_dates(answer):
    requests = answer(rows(row(), row("2026-12-19", "187067.123456789012345678901234567890"), row("2026-12-21", "1.5e2")))
    rates = fetch()
    assert rates == {
        date(2026, 12, 14): D("187067"),
        date(2026, 12, 19): D("187067.123456789012345678901234567890"),
        date(2026, 12, 21): D("150"),
    }
    assert all(type(rate) is Decimal for rate in rates.values())
    (request,) = requests
    assert request.full_url == (
        "https://api.frankfurter.dev/v2/rates?base=XAU&quotes=TRY&from=2026-12-14&to=2026-12-21"
    )
    assert request.get_method() == "GET" and request.data is None and request.timeout == 3
    assert {name.lower(): value for name, value in request.header_items()} == {
        "host": "api.frankfurter.dev", "user-agent": "price-client/1.0",
    }


def test_missing_dates_and_unknown_extra_keys_are_accepted(answer):
    answer(b"[]")
    assert fetch() == {}
    answer(b'[{"date":"2026-12-20","base":"XAU","quote":"TRY","rate":2,"note":"x"}]')
    assert fetch() == {date(2026, 12, 20): D(2)}


@pytest.mark.parametrize("body", [
    rows(row("2026-12-13")), rows(row("2026-12-22")),
    rows(row("20261214")), rows(row("2026-W51-1")), rows(row("2026-12-32")), rows(row("")),
    rows(row(base='"USD"')), rows(row(quote='"EUR"')), rows(row(base="null")), rows(row(quote='["TRY"]')),
    rows(row(rate="0")), rows(row(rate="-1")), rows(row(rate="-0.5")),
    rows(row(rate="NaN")), rows(row(rate="Infinity")), rows(row(rate="-Infinity")),
    rows(row(rate='"187067"')), rows(row(rate="true")), rows(row(rate="null")), rows(row(rate="[1]")),
    rows(row(rate="1e99999999999999999999999")),
    rows(row(), row()), rows(row(), row(rate="5")),
    rows(row(), "7"), rows(row(), "null"), rows('{"date":"2026-12-14","base":"XAU","quote":"TRY"}'),
    rows(row(), row("2026-12-15", "0")),  # one bad row rejects the whole answer
    b'{"date":"2026-12-14","base":"XAU","quote":"TRY","rate":1}', b"null", b"", b"<html>", b"[", b"\xff\xfe\xff",
    b"[" * 60000,
])
def test_any_other_answer_is_refused(answer, body):
    answer(body)
    fails()


def test_size_limit_counts_the_exact_byte(answer):
    body = rows(row())
    answer(body + b" " * (65536 - len(body)))
    assert fetch() == {START: D("187067")}
    answer(body + b" " * (65537 - len(body)))
    fails()


@pytest.mark.parametrize("error", [
    TimeoutError("private"), ConnectionRefusedError("private"), socket.gaierror("private"),
    ssl.SSLError("private"), http.client.BadStatusLine("private"), http.client.IncompleteRead(b"private"),
])
def test_network_errors_become_the_fixed_error(answer, error):
    answer(error=error)
    fails()


@pytest.mark.parametrize("status", [201, 204, 400, 404, 429, 500, 503])
def test_every_other_status_fails(answer, status):
    answer(rows(row()), status=status)
    fails()


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_redirects_are_not_followed(answer, status):
    requests = answer(rows(row()), status=status, headers=[("Location", "https://other.example.invalid/")])
    fails()
    assert len(requests) == 1


def test_a_slow_drip_ends_at_the_time_limit(answer, monkeypatch):
    class Drip(io.BytesIO):
        def read1(self, size=-1):
            now[0] += 1
            return super().read1(1)
    now = [0.0]
    monkeypatch.setattr(price_provider, "monotonic", lambda: now[0])
    body = rows(row())
    monkeypatch.setattr(io, "BytesIO", Drip)
    answer(body)
    fails()
    assert now[0] <= 5


@pytest.fixture
def loopback(monkeypatch):
    """A raw HTTP server on 127.0.0.1 that sends `first` at once and then `drip` until the test ends."""
    stop, listeners, threads = threading.Event(), [], []

    def serve(first, drip=b"", every=0.05):
        listener = socket.create_server(("127.0.0.1", 0))
        listeners.append(listener)

        def run():
            connection, _ = listener.accept()
            with connection:
                connection.recv(4096)
                try:
                    connection.sendall(first)
                    while not stop.wait(every):
                        connection.sendall(drip)
                except OSError:
                    pass  # the client gave up
        threads.append(threading.Thread(target=run, daemon=True))
        threads[-1].start()
        monkeypatch.setenv("no_proxy", "127.0.0.1")
        monkeypatch.setattr(price_provider, "RATES_URL", f"http://127.0.0.1:{listener.getsockname()[1]}/")
        monkeypatch.setattr(price_provider, "TIMEOUT_SECONDS", 0.5)
    yield serve
    stop.set()
    [thread.join(5) for thread in threads]
    [listener.close() for listener in listeners]


OK_HEAD = b"HTTP/1.1 200 OK\r\n"


@pytest.mark.parametrize("first,drip", [
    (OK_HEAD + b"X-Slow: ", b"a"),  # one header line that never ends
    (OK_HEAD, b"X-Slow: a\r\n"),  # ever more header lines
    (OK_HEAD + b"Transfer-Encoding: chunked\r\n\r\n", b"0"),  # a chunk size that never ends
    (OK_HEAD + b"Content-Length: 9000\r\n\r\n[", b" "),  # a body that never ends
    (OK_HEAD + b"Content-Length: 9000\r\n\r\n[", b""),  # nothing more at all
], ids=["header-line", "header-lines", "chunk-size", "body", "silence"])
def test_the_limit_covers_the_whole_answer_however_it_trickles(loopback, first, drip):
    loopback(first, drip)
    started = time.monotonic()
    fails()
    assert time.monotonic() - started < 1.5


def test_a_slow_name_lookup_is_limited_and_its_late_result_dropped(monkeypatch, loopback):
    body = rows(row())
    loopback(OK_HEAD + b"Content-Length: %d\r\n\r\n" % len(body) + body)
    lookup, held, looked_up = socket.getaddrinfo, threading.Event(), threading.Event()
    def slow(*args, **kwargs):
        held.wait(10)
        looked_up.set()
        return lookup(*args, **kwargs)
    monkeypatch.setattr(socket, "getaddrinfo", slow)
    started = time.monotonic()
    fails()
    assert time.monotonic() - started < 1.5 and not looked_up.is_set()
    held.set()
    assert looked_up.wait(5)


def test_a_thread_that_cannot_start_is_a_provider_error(monkeypatch, answer):
    answer(rows(row()))
    def refuse(self):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(threading.Thread, "start", refuse)
    fails()


def test_a_normal_loopback_answer_is_read(loopback):
    body = rows(row())
    loopback(OK_HEAD + b"Content-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
    assert fetch() == {START: D("187067")}


@pytest.mark.parametrize("base,quote", [
    ("TRY", "TRY"), ("TRY", "XAU"), ("GBP", "TRY"), ("XAU", "GBP"), ("", "TRY"), ("XAU&x=1", "TRY"), (None, "TRY"),
])
def test_unknown_codes_never_reach_the_network(answer, base, quote):
    requests = answer(rows(row()))
    with pytest.raises(PriceProviderError):
        fetch_rates(base, quote, START, END)
    assert requests == []


@pytest.mark.parametrize("base,quote", [("TRY", "USD"), ("USD", "EUR"), ("EUR", "TRY"), ("XAU", "USD")])
def test_every_mvp_pair_is_allowed(answer, base, quote):
    answer(rows(row(base=json.dumps(base), quote=json.dumps(quote))))
    assert fetch_rates(base, quote, START, END) == {START: D("187067")}


def test_unit_prices_are_exact_and_half_even():
    # 187067 / 31.1034768 = 6014.343708353...; 4000.5 / 31.1034768 = 128.61906164779...
    assert str(unit_price("gold", D("187067"))) == "6014.34370835"
    assert str(unit_price("gold", D("4000.5"))) == "128.61906165"
    assert unit_price("currency", D("41.25")) == D("41.25")
    assert unit_price("currency", D("0.023456785")) == D("0.02345678")
    assert unit_price("currency", D("0.023456775")) == D("0.02345678")
    # The largest storable price has 38 digits, more than Decimal's default context keeps.
    assert unit_price("currency", D("999999999999999999999999999999.99999999")) == D("999999999999999999999999999999.99999999")


@pytest.mark.parametrize("kind,rate", [
    ("currency", "0.000000005"), ("currency", "1e-5000"), ("gold", "1e-8"),
    ("currency", "1e30"), ("currency", "1e5000"), ("currency", "999999999999999999999999999999.999999999"),
])
def test_a_rate_that_cannot_be_stored_is_a_provider_error(kind, rate):
    with pytest.raises(PriceProviderError):
        unit_price(kind, D(rate))
