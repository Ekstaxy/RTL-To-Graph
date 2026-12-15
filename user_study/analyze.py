"""Summarize the user-study answers exported from Netlify (Forms > user-study > Download as CSV).

    python analyze.py submissions.csv [site/pairs.json] [--exclude KEY ...]

--exclude drops a submission whose Netlify id, or whose payload "submitted" / "started" timestamp,
starts with KEY (use it for team members' own test answers).
--version keeps only submissions whose study version starts with V (2026-11-e and later show the
x7 block diagrams; earlier versions the e3 ones), e.g. --version 2026-11-e

Prints, without any email or name:
  blind test   how often RTL-To-Graph was picked against today's open-source output, per kind, per pair
               and per role, with a two-sided sign test against 50% (ties "same" left out) and a
               confidence-weighted share
  vs authors   mean 1-5 "enough without the author's figure" per labelled item
  intent       mean and spread of every 1-5 question, NPS, counts for every multiple-choice question
  free text    every "why", "wish" and "other feedback" answer, unattributed
Writes contacts.csv next to the export (email and opt-ins only), so the analysis output can be
shared without personal data.
"""
import csv
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

args = sys.argv[1:]
OPTS = ("--exclude", "--version")
EXCLUDE = [args[i + 1] for i, a in enumerate(args) if a == "--exclude" and i + 1 < len(args)]
VERSIONS = [args[i + 1] for i, a in enumerate(args) if a == "--version" and i + 1 < len(args)]
pos = [a for i, a in enumerate(args) if a not in OPTS and (i == 0 or args[i - 1] not in OPTS)]
src = Path(pos[0])
pairs_path = Path(pos[1]) if len(pos) > 1 else Path(__file__).with_name("site") / "pairs.json"
PAIRS = {p["id"]: p for p in json.loads(pairs_path.read_text(encoding="utf-8"))}

rows = list(csv.DictReader(src.open(encoding="utf-8-sig")))
subs, contacts = [], []
for r in rows:
    if (r.get("bot-field") or "").strip():
        continue
    try:
        p = json.loads(r["payload"])
    except (KeyError, json.JSONDecodeError):
        print("skipped a row without a readable payload")
        continue
    if VERSIONS and not any(str(p.get("version", "")).startswith(v) for v in VERSIONS):
        continue
    keys = [r.get("id") or "", str(p.get("submitted", "")), str(p.get("started", ""))]
    if any(k and x.startswith(k) for k in EXCLUDE for x in keys):
        print("excluded one submission by --exclude")
        continue
    subs.append(p)
    if (r.get("email") or "").strip():
        contacts.append({k: r.get(k, "") for k in ("email", "interview", "beta", "results")})

ROLE = {"professor": "教授/研究員", "phd": "博士生", "master": "碩士生", "undergrad": "大學部", "industry": "業界", "other": "其他"}


def sign_p(k, n):
    """Two-sided exact binomial test of k successes in n against p = 0.5."""
    if n == 0:
        return float("nan")
    tail = sum(math.comb(n, i) for i in range(0, min(k, n - k) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def share(items):
    dec = [b for b in items if b["picked"] != "same"]
    k = sum(b["picked"] == "ours" for b in dec)
    w = sum(b["conf"] * (1 if b["picked"] == "ours" else -1) for b in dec)
    wt = sum(b["conf"] for b in dec)
    return len(items), len(dec), k, sign_p(k, len(dec)), (0.5 + w / wt / 2) if wt else float("nan")


def line(label, items):
    n, d, k, p, cw = share(items)
    pct = f"{k / d:5.0%}" if d else "   - "
    print(f"  {label:<34} {n:>4} answers  ours {k:>3}/{d:<3} {pct}   same {n - d:>3}   sign-test p={p:.3f}   conf-weighted {cw:.0%}")


print(f"{len(subs)} submissions (of {len(rows)} rows), {len(contacts)} left an email\n")
roles = Counter(s["answers"].get("role") for s in subs)
print("roles:", ", ".join(f"{ROLE.get(k, k)} {v}" for k, v in roles.most_common()))
mins = [s.get("minutes") for s in subs if isinstance(s.get("minutes"), (int, float))]
if mins:
    print(f"minutes: median {statistics.median(mins):.1f}, range {min(mins):.1f}-{max(mins):.1f}")

blind = [dict(b, role=s["answers"].get("role")) for s in subs for b in s.get("blind", [])]
print("\nBLIND TEST: share of decided answers that picked RTL-To-Graph")
line("all", blind)
for k in ("block", "timing", "fsm"):
    line(k, [b for b in blind if b["kind"] == k])
line("core 12 only", [b for b in blind if not b.get("extra")])
line("ours shown as A", [b for b in blind if b["ours_side"] == "A"])
line("ours shown as B", [b for b in blind if b["ours_side"] == "B"])
print(" by role")
for r in roles:
    line(ROLE.get(r, str(r)), [b for b in blind if b["role"] == r])
print(" by pair")
by = defaultdict(list)
for b in blind:
    by[b["id"]].append(b)
for pid in sorted(by, key=lambda x: (PAIRS.get(x, {}).get("kind", ""), x)):
    line(f"{pid} vs {PAIRS.get(pid, {}).get('theirs_label', '?')[:14]}", by[pid])
ms = [b["ms"] for b in blind if b.get("ms")]
if ms:
    print(f"  seconds per pair: median {statistics.median(ms) / 1000:.0f}")

print("\nAGAINST THE AUTHORS' OWN FIGURES (labelled, 1 = not enough, 5 = fully enough without the author's figure)")
for pid, p in PAIRS.items():
    if p.get("mode") != "rate":
        continue
    v = [int(s["answers"][f"rate_{pid}"]) for s in subs if s["answers"].get(f"rate_{pid}") not in (None, "")]
    if v:
        print(f"  {pid:<16} {p['kind']:<7} mean {statistics.mean(v):.2f}  4-5: {sum(x >= 4 for x in v)}/{len(v)}  "
              + " ".join(f"{i}:{v.count(i)}" for i in range(1, 6)))

print("\nINTENT (1-5)")
for q in ("want_block", "want_fsm", "want_timing", "want_agent", "value_proof"):
    v = [int(s["answers"][q]) for s in subs if s["answers"].get(q) not in (None, "")]
    if v:
        print(f"  {q:<12} mean {statistics.mean(v):.2f}  sd {statistics.pstdev(v):.2f}  n {len(v)}  4-5: {sum(x >= 4 for x in v)}/{len(v)}  "
              + " ".join(f"{i}:{v.count(i)}" for i in range(1, 6)))
rec = [int(s["answers"]["recommend"]) for s in subs if s["answers"].get("recommend") not in (None, "")]
if rec:
    pro, det = sum(x >= 9 for x in rec), sum(x <= 6 for x in rec)
    print(f"  recommend    mean {statistics.mean(rec):.1f}  NPS {round(100 * (pro - det) / len(rec))}  (promoters {pro}, detractors {det}, n {len(rec)})")

print("\nCHOICES")
for q in ("field", "hdl_years", "read_freq", "current_way", "use_case", "concern", "form"):
    c = Counter()
    for s in subs:
        v = s["answers"].get(q)
        c.update(v if isinstance(v, list) else [v] if v else [])
    print(f"  {q:<12} " + ", ".join(f"{k} {n}" for k, n in c.most_common()))

print("\nFREE TEXT")
for b in blind:
    if b.get("why"):
        print(f"  [why {b['id']}, picked {b['picked']}] {b['why']}")
for s in subs:
    for k, v in s["answers"].items():
        if k.startswith("rate_why_") and (v or "").strip():
            print(f"  [missing vs author, {k[9:]}] {v.strip()}")
for q in ("wish", "other_feedback"):
    for s in subs:
        if (s["answers"].get(q) or "").strip():
            print(f"  [{q}] {s['answers'][q].strip()}")

out = src.with_name("contacts.csv")
with out.open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["email", "interview", "beta", "results"])
    w.writeheader()
    w.writerows(contacts)
print(f"\ncontacts written to {out} (keep it private)")
