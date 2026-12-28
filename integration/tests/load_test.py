#!/usr/bin/env python3
"""Sends many campaigns at the same time, to one or more instances of the service that use the same database.

    python integration/tests/load_test.py http://localhost:8000 [http://localhost:8001 ...] [--key KEY] [--n 1500] [--threads 16]

Every payment number is used by two campaigns for different patients. Each pair must be found exactly once, whatever instance
got which one. All campaigns are invented, and erased at the end. Use a test database: the audit log keeps their IDs.
"""
import argparse
import json
import random
import threading
import time
import urllib.error
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("urls", nargs="+")
ap.add_argument("--key", default="")
ap.add_argument("--n", type=int, default=1500)
ap.add_argument("--threads", type=int, default=16)
a = ap.parse_args()
FIRST = "Rafiqul Nasrin Kamal Salma Jamal Ayesha Habib Farida Selim Moriom Tareq Rokeya Anwar Shirin Babul Parul".split()
LAST = "Islam Akter Hossain Khatun Uddin Mondal Rahman Begum Sarker Biswas Chowdhury Talukder Mia Sultana Barua Das".split()
HOSPITALS = ["Dhaka Medical College Hospital", "Square Hospital", "Chittagong Medical College Hospital", "Khulna Medical College Hospital"]
WORDS = "please help family hospital treatment money operation doctor month week land sold loan children school father mother hope share".split()
rnd = random.Random(7)


def campaign(i):
    name, hospital = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}", rnd.choice(HOSPITALS)
    doc = f"{hospital}\nCOST ESTIMATE\nPatient Name: {name}\nDiagnosis: Chronic Kidney Disease\nTotal: Tk 2,50,000"
    return {"campaign_id": f"load-{i}", "text": " ".join(rnd.choices(WORDS, k=60)), "patient_name": name, "hospital": hospital, "amount_bdt": 250000,
            "payment_number": f"017{i // 2:08d}", "documents": [{"doc_id": "d", "doc_type": "cost_estimate", "text": doc}]}


def call(url, body=None, method=None):
    r = urllib.request.Request(url, json.dumps(body).encode() if body else None, {"Content-Type": "application/json", "X-API-Key": a.key}, method=method)
    try:
        with urllib.request.urlopen(r, timeout=120) as x:
            return x.status, x.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


jobs = [campaign(i) for i in range(a.n)]
rnd.shuffle(jobs)
jobs, times, bad, pairs, lock = list(enumerate(jobs)), [], [], [], threading.Lock()


def work(todo, do):
    def loop():
        while True:
            with lock:
                if not todo:
                    return
                job = todo.pop()
            do(*job)
    ts = [threading.Thread(target=loop) for _ in range(a.threads)]
    [t.start() for t in ts]
    [t.join() for t in ts]


def send(k, body):
    t = time.monotonic()
    status, answer = call(a.urls[k % len(a.urls)] + "/v1/analyze/campaign", body)
    t = time.monotonic() - t
    with lock:
        times.append(t)
        if status != 200:
            bad.append(status)
            return
        me = int(body["campaign_id"][5:])
        pairs.extend(me // 2 for m in json.loads(answer)["case_matches"] if "same_payment" in m["shared"] and m["campaign_id"] == f"load-{me ^ 1}")


ids, start = [b["campaign_id"] for _, b in jobs], time.monotonic()
work(jobs, send)
total = time.monotonic() - start
times.sort()
twice = len(pairs) - len(set(pairs))
print(f"{len(times)} campaigns, {a.threads} at once, {len(a.urls)} instances: {len(times) / total:.0f} a second, "
      f"half within {times[len(times) // 2] * 1000:.0f} ms, 95% within {times[int(len(times) * .95)] * 1000:.0f} ms, longest {times[-1] * 1000:.0f} ms")
print(f"errors {len(bad)} {sorted(set(bad))}, pairs with one payment number: {len(set(pairs))} of {a.n // 2} reported, {twice} of them twice")
known = [json.loads(call(u + "/health")[1])["cases_registered"] for u in a.urls]
gone = []
work([(c, None) for c in ids], lambda c, _: gone.append(call(f"{a.urls[0]}/v1/cases/{c}", method="DELETE")[0]))
print(f"known campaigns {known}, erased {gone.count(204)}")
raise SystemExit(bool(bad or twice or gone.count(204) != a.n))
