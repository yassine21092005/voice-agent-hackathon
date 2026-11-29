"""Read-only parity check against a separately running upstream server using the same ERP snapshot."""
import json
import statistics
import sys
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import urlopen


def read(base, path):
    try:
        response = urlopen(base.rstrip("/") + "/api/forecast/" + path, timeout=180)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def compare(original, copy):
    count = 0

    def check(path):
        nonlocal count
        expected = read(original, path)
        actual = read(copy, path)
        if expected != actual:
            raise AssertionError(f"Different HTTP status or JSON for {path}")
        count += 1
        return actual[1]

    outlook = check("shortages")
    for horizon in (7, 14):
        check(f"shortages?horizon={horizon}")
        for item in outlook["items"]:
            check(f"products/{item['productId']}?horizon={horizon}")
    days = outlook["days"]
    for day in [days[2], days[-1]]:
        check(f"shortages?date={day}&horizon=14")
        for item in outlook["items"][:3]:
            pid = item["productId"]
            check(f"products/{pid}?date={day}&horizon=7")
            check(f"products/{pid}/risk?date={day}")
    for path in ("products/unknown", "shortages?horizon=15", "shortages?date=bad", "shortages?date=2000-01-01"):
        check(path)
    report = check("backtest")
    print(f"{count} matching HTTP responses; {len(outlook['items'])} products; business date {outlook['today']}.")
    print("Backtest:", json.dumps({k: report.get(k) for k in ("testStart", "testEnd", "weekTotal", "intervalCoverage")}))
    print("Methods:", json.dumps(report["methods"][0]))
    for label, path in [("outlook", "shortages"), ("product", "products/" + outlook["items"][0]["productId"]), ("method", "backtest")]:
        samples = [[], []]
        for _ in range(7):
            for group, server in zip(samples, (original, copy)):
                start = perf_counter()
                read(server, path)
                group.append((perf_counter() - start) * 1000)
        print(f"{label} median ms, upstream/copy: {statistics.median(samples[0]):.1f} / {statistics.median(samples[1]):.1f}")


if __name__ == "__main__":
    compare(*sys.argv[1:])
