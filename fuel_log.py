"""Fuel log: the owner's own fill-up records (date, odometer, litres, price) and the mileage worked out from them.

Mileage uses the full-to-full method, the only accurate one for a pump-filled tank:
  1. Fill until the nozzle clicks off and tick "Full tank".
  2. Every fill after that counts its litres towards the next full tank.
  3. At the next full tank: km driven = odometer difference, litres = everything put in since the last full tank.
A fill you forgot to log breaks that stretch ("I missed logging the previous fill-up"), so it is left out
of the averages instead of spoiling them.

Entries live in <car folder>/fuel_log.json next to the car's trips, so they survive app updates.
"""
import csv, io, json, os, re, threading, time, uuid
from datetime import date as _date, datetime, timedelta

import cars

_LOCK = threading.RLock()
KMPL_MIN, KMPL_MAX = 2.0, 60.0          # outside this a stretch is flagged "check" and left out of the averages
CSV_COLUMNS = ["date", "odometer_km", "litres", "price_per_litre", "total_cost", "full_tank",
               "missed_previous", "station", "notes", "km_since_last_full", "km_per_litre"]


def _file():
    return os.path.join(cars.car_dir(), "fuel_log.json")


def _load():
    path = _file()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except FileNotFoundError:
        return []
    except (ValueError, OSError):
        try:                                            # unreadable file: keep it for inspection, start a fresh log
            os.replace(path, path + ".corrupt-%d" % time.time())
        except OSError:
            pass
        return []


def _save(entries):
    path = _file()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


# ------------------------------------------------------------------ validation

def _num(v, name, lo, hi, required=True):
    if v is None or str(v).strip() == "":
        if required:
            raise ValueError(f"{name} is required.")
        return None
    try:
        x = float(str(v).replace(",", "").strip())
    except ValueError:
        raise ValueError(f"{name} must be a number.")
    if not (lo < x <= hi):
        raise ValueError(f"{name} looks wrong ({x:g}).")
    return x


def _flag(v):
    return v is True or str(v).strip().lower() in ("1", "true", "yes", "y", "on")


def _day(v):
    s = str(v or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            d = datetime.strptime(s, fmt).date()
            break
        except ValueError:
            d = None
    if d is None:
        raise ValueError("Enter the date of the fill-up.")
    if d > _date.today() + timedelta(days=366):
        raise ValueError("That date is too far in the future.")
    return d.isoformat()


def clean(body, default_price=None):
    """Turn what the form sent into a stored entry (without id). Raises ValueError with a message for the owner."""
    litres = _num(body.get("litres"), "Litres", 0, 150)
    odo = _num(body.get("odo_km"), "Odometer", 0, 2_000_000)
    price = _num(body.get("price_l"), "Price per litre", 0, 10_000, required=False)
    total = _num(body.get("total"), "Total cost", 0, 1_000_000, required=False)
    if price is None and total is not None:
        price = total / litres
    if price is None and default_price:
        price = float(default_price)
    if price is None:
        raise ValueError("Enter the price per litre or the total cost.")
    if total is None:
        total = litres * price
    return {"date": _day(body.get("date")), "odo_km": round(odo, 1), "litres": round(litres, 2),
            "price_l": round(price, 2), "total": round(total, 2),
            "full": _flag(body.get("full", True)), "missed": _flag(body.get("missed", False)),
            "station": str(body.get("station") or "").strip()[:60], "note": str(body.get("note") or "").strip()[:200]}


# ------------------------------------------------------------------ maths

def _ordered(entries):
    return sorted(entries, key=lambda e: (e["odo_km"], e["date"]))


def analyse(entries):
    """Add km / km_per_litre to the entries that close a full-to-full stretch and total everything up."""
    rows = [dict(e) for e in _ordered(entries)]
    anchor, pend_l, pend_cost, broken = None, 0.0, 0.0, False
    segs = []
    for e in rows:
        e["km"] = e["kmpl"] = None
        e["check"] = False
        if anchor is not None:
            pend_l += e["litres"]
            pend_cost += e["total"]
            broken = broken or e.get("missed", False)
        if not e.get("full"):
            continue
        if anchor is not None and not broken:
            km = e["odo_km"] - anchor["odo_km"]
            if km > 0 and pend_l > 0:
                kmpl = km / pend_l
                e["km"], e["kmpl"] = round(km, 1), round(kmpl, 2)
                if KMPL_MIN <= kmpl <= KMPL_MAX:
                    segs.append((km, pend_l, pend_cost))
                else:
                    e["check"] = True                   # odometer or litres probably mistyped
            elif km <= 0:
                e["check"] = True
        anchor, pend_l, pend_cost, broken = e, 0.0, 0.0, False
    return rows, segs


def stats(entries, tank_l=None):
    rows, segs = analyse(entries)
    km = sum(s[0] for s in segs)
    lit = sum(s[1] for s in segs)
    cost = sum(s[2] for s in segs)
    kmpls = [r["kmpl"] for r in rows if r["kmpl"] and KMPL_MIN <= r["kmpl"] <= KMPL_MAX]
    spend = sum(e["total"] for e in entries)
    litres = sum(e["litres"] for e in entries)
    now = _date.today().isoformat()[:7]
    months = {}
    for e in entries:
        m = months.setdefault(e["date"][:7], {"month": e["date"][:7], "spend": 0.0, "litres": 0.0})
        m["spend"] += e["total"]
        m["litres"] += e["litres"]
    monthly = [{"month": m["month"], "spend": round(m["spend"], 2), "litres": round(m["litres"], 2)}
               for m in sorted(months.values(), key=lambda m: m["month"])][-12:]
    avg = round(km / lit, 2) if lit else None
    return {
        "count": len(entries),
        "total_litres": round(litres, 2), "total_spend": round(spend, 2),
        "avg_price": round(spend / litres, 2) if litres else None,
        "tracked_km": round(km, 1), "stretches": len(segs),
        "avg_kmpl": avg, "last_kmpl": kmpls[-1] if kmpls else None,
        "best_kmpl": max(kmpls) if kmpls else None, "worst_kmpl": min(kmpls) if kmpls else None,
        "cost_per_km": round(cost / km, 2) if km else None,
        "month_spend": round(months.get(now, {}).get("spend", 0.0), 2),
        "month_litres": round(months.get(now, {}).get("litres", 0.0), 2),
        "monthly": monthly,
        "range_km": round(avg * tank_l) if avg and tank_l else None,
    }


# ------------------------------------------------------------------ public API

def listing(tank_l=None):
    """Everything the Fuel Log screen needs, newest fill-up first."""
    with _LOCK:
        entries = _load()
    rows, _ = analyse(entries)
    rows.reverse()
    return {"entries": rows, "stats": stats(entries, tank_l)}


def add(body, default_price=None):
    e = clean(body, default_price)
    e["id"] = uuid.uuid4().hex[:10]
    e["created"] = time.time()
    with _LOCK:
        entries = _load()
        entries.append(e)
        _save(entries)
    return e


def edit(eid, body, default_price=None):
    new = clean(body, default_price)
    with _LOCK:
        entries = _load()
        for i, e in enumerate(entries):
            if e.get("id") == eid:
                entries[i] = dict(e, **new)
                _save(entries)
                return entries[i]
    raise KeyError("That fill-up no longer exists.")


def delete(eid):
    with _LOCK:
        entries = _load()
        keep = [e for e in entries if e.get("id") != eid]
        if len(keep) == len(entries):
            raise KeyError("That fill-up no longer exists.")
        _save(keep)


def previous_full_odo(entry):
    """Odometer of the last full tank before this entry, or None."""
    with _LOCK:
        entries = _load()
    prev = [e["odo_km"] for e in entries if e.get("full") and e.get("id") != entry.get("id") and e["odo_km"] < entry["odo_km"]]
    return max(prev) if prev else None


def latest_odo():
    with _LOCK:
        entries = _load()
    return max((e["odo_km"] for e in entries), default=None)


def to_csv():
    with _LOCK:
        entries = _load()
    rows, _ = analyse(entries)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(CSV_COLUMNS)
    for r in rows:
        w.writerow([r["date"], r["odo_km"], r["litres"], r["price_l"], r["total"], "yes" if r["full"] else "no",
                    "yes" if r.get("missed") else "no", r.get("station", ""), r.get("note", ""),
                    r["km"] if r["km"] is not None else "", r["kmpl"] if r["kmpl"] is not None else ""])
    return out.getvalue()


def import_csv(raw, default_price=None):
    """Add fill-ups from a CSV in the export's format. Rows already in the log are skipped."""
    text = raw.decode("utf-8-sig", "replace") if isinstance(raw, (bytes, bytearray)) else raw
    reader = csv.DictReader(io.StringIO(text))
    names = {re.sub(r"[^a-z]", "", (n or "").lower()): n for n in (reader.fieldnames or [])}
    need = ("date", "odometerkm", "litres")
    if any(k not in names for k in need):
        return {"ok": False, "error": "This doesn't look like a fuel log CSV: it needs the columns date, odometer_km and litres."}
    get = lambda row, key: row.get(names[key]) if key in names else None
    added = skipped = bad = 0
    with _LOCK:
        entries = _load()
        seen = {(e["date"], round(e["odo_km"]), round(e["litres"], 1)) for e in entries}
        for row in reader:
            try:
                e = clean({"date": get(row, "date"), "odo_km": get(row, "odometerkm"), "litres": get(row, "litres"),
                           "price_l": get(row, "priceperlitre"),
                           "total": get(row, "totalcost"),
                           "full": (get(row, "fulltank") or "yes"), "missed": get(row, "missedprevious") or "no",
                           "station": get(row, "station"), "note": get(row, "notes")}, default_price)
            except ValueError:
                bad += 1
                continue
            key = (e["date"], round(e["odo_km"]), round(e["litres"], 1))
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            e["id"], e["created"] = uuid.uuid4().hex[:10], time.time()
            entries.append(e)
            added += 1
        if added:
            _save(entries)
    return {"ok": True, "added": added, "skipped": skipped, "bad": bad}
