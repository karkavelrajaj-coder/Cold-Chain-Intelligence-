"""Simulation engine for the Cold Chain Control Room demo.

Pure Python (no Streamlit), so the business logic can be tested on its own.
Everything here is SIMULATED: trucks, sensors, batches, customers and prices
are made up to show the flow. Temperature limits are illustrative examples
that the Quality team would approve in a real project.

Time model: one "tick" = 5 simulated minutes. A trip runs 48 ticks (4 hours)
starting at 06:00. Reading number t covers minutes [t*5, (t+1)*5).
"""
from __future__ import annotations

import zlib

STEP_MIN = 5
MAX_TICK = 47
START_MIN = 6 * 60  # 06:00

COOL_TICKS = 12  # a cooling fault lasts 12 ticks = 60 minutes
GAP_TICKS = 9    # a sensor dropout lasts 9 ticks = 45 minutes

ESC_SUPERVISOR = 15   # minutes without acknowledgement
ESC_MANAGEMENT = 30

SETPOINT = {"Mango": 13.0, "Banana": 14.0}
DEFAULT_LIMITS = {
    "Mango": {"min": 11.0, "max": 15.0, "allowed": 30},
    "Banana": {"min": 13.0, "max": 15.0, "allowed": 30},
}
UNIT_COST = {"Mango": 120, "Banana": 60}  # AED per crate, example values
OPS_POOL = ["Fatima (Operations)", "Omar (Operations)"]

NOT = "Not exposed"
BRIEF = "Exposed briefly"
OVER = "Exposed over limit"
CHECK = "Needs checking"

WAREHOUSE_A = (25.13, 55.23)  # fictional depot positions
TRUCKS = {
    "TRK-01": {
        "product": "Mango", "driver": "Rashid", "depot": WAREHOUSE_A,
        "stops": [
            {"name": "Al Noor Supermarket, Deira", "lat": 25.27, "lon": 55.32, "tick": 12},
            {"name": "Fresh Basket, Sharjah", "lat": 25.35, "lon": 55.40, "tick": 24},
            {"name": "City Mart, Ajman", "lat": 25.41, "lon": 55.44, "tick": 40},
        ],
    },
    "TRK-02": {
        "product": "Banana", "driver": "Imran", "depot": (25.01, 55.06),
        "stops": [
            {"name": "Green Valley Grocers, Marina", "lat": 25.08, "lon": 55.14, "tick": 8},
            {"name": "Palm Fresh, Jumeirah", "lat": 25.20, "lon": 55.26, "tick": 20},
        ],
    },
    "TRK-03": {
        "product": "Mango", "driver": "Suresh", "depot": (25.31, 55.47),
        "stops": [
            {"name": "Sunrise Mart, Mirdif", "lat": 25.22, "lon": 55.42, "tick": 14},
            {"name": "Harvest Hub, Silicon Oasis", "lat": 25.12, "lon": 55.38, "tick": 30},
            {"name": "Daily Fresh, Umm Suqeim", "lat": 25.14, "lon": 55.20, "tick": 44},
        ],
    },
}

_START_BATCHES = [
    ("B-101", "TRK-01", 40, 0), ("B-102", "TRK-01", 60, 1), ("B-103", "TRK-01", 50, 2),
    ("B-201", "TRK-02", 30, 0), ("B-202", "TRK-02", 45, 1),
    ("B-301", "TRK-03", 35, 0), ("B-302", "TRK-03", 40, 1), ("B-303", "TRK-03", 30, 2),
]


# ---------------------------------------------------------------- state ----
def new_state() -> dict:
    batches = []
    for bid, truck, qty, stop in _START_BATCHES:
        batches.append({
            "id": bid, "truck": truck, "product": TRUCKS[truck]["product"],
            "qty": qty, "stop": stop, "loaded_tick": 0, "delivered_tick": None,
        })
    return {
        "tick": 0,
        "limits": {p: dict(v) for p, v in DEFAULT_LIMITS.items()},
        "batches": batches,
        "faults": {},
        "incidents": {},
        "counter": 0,
        "auto_driver": True,
        "log": [],
    }


def clock(tick: int) -> str:
    m = START_MIN + tick * STEP_MIN
    return f"{(m // 60) % 24:02d}:{m % 60:02d}"


def log(state: dict, who: str, text: str, tick: int | None = None) -> None:
    state["log"].append({"tick": state["tick"] if tick is None else tick, "who": who, "text": text})


def due_tick(batch: dict) -> int:
    return TRUCKS[batch["truck"]]["stops"][batch["stop"]]["tick"]


def customer(batch: dict) -> str:
    return TRUCKS[batch["truck"]]["stops"][batch["stop"]]["name"]


# ------------------------------------------------------------ readings ----
def reading(state: dict, truck: str, t: int):
    """Temperature in degrees C at tick t, or None when the sensor is silent."""
    fault = state["faults"].get(truck)
    if fault and fault["type"] == "gap" and fault["start"] <= t < fault["start"] + GAP_TICKS:
        return None
    product = TRUCKS[truck]["product"]
    rng = zlib.crc32(f"{truck}-{t}".encode()) / 4294967295.0
    value = SETPOINT[product] + (rng - 0.5) * 1.0
    if any(s["tick"] == t for s in TRUCKS[truck]["stops"]):
        value += 2.9  # door open at a delivery stop: a short, harmless spike
    if fault and fault["type"] == "cooling":
        dt = t - fault["start"]
        if 0 <= dt < COOL_TICKS:
            value += min(6.0, 1.5 * (dt + 1))
        elif COOL_TICKS <= dt < COOL_TICKS + 3:
            value += max(0.0, 4.0 - 2.0 * (dt - COOL_TICKS))
    return round(value, 1)


def position(truck: str, t: int) -> tuple[float, float]:
    spec = TRUCKS[truck]
    pts = [(0, spec["depot"])] + [(s["tick"], (s["lat"], s["lon"])) for s in spec["stops"]]
    if t >= pts[-1][0]:
        return pts[-1][1]
    for (t0, p0), (t1, p1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            f = (t - t0) / (t1 - t0) if t1 > t0 else 1.0
            return (p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f)
    return pts[0][1]


def status_of(state: dict, truck: str, t: int | None = None) -> str:
    t = state["tick"] if t is None else t
    v = reading(state, truck, t)
    lim = state["limits"][TRUCKS[truck]["product"]]
    if v is None:
        return "no signal"
    if v < lim["min"] or v > lim["max"]:
        return "out of range"
    return "in range"


# ------------------------------------------------------------ episodes ----
def episodes(state: dict, truck: str, now: int) -> list[dict]:
    """Stretches of time a truck was out of range ('temp') or silent ('gap')."""
    lim = state["limits"][TRUCKS[truck]["product"]]
    out: list[dict] = []
    cur = None
    for t in range(0, now + 1):
        v = reading(state, truck, t)
        if v is None:
            kind = "gap"
        elif v < lim["min"] or v > lim["max"]:
            kind = "temp"
        else:
            kind = None
        if kind and cur and cur["kind"] == kind:
            cur["end"] = t
        else:
            if cur:
                out.append(cur)
            cur = {"truck": truck, "kind": kind, "start": t, "end": t, "peak": None} if kind else None
        if cur and kind == "temp":
            dev = v - lim["max"] if v > lim["max"] else lim["min"] - v
            if cur["peak"] is None or dev > cur.get("dev", -1):
                cur["peak"], cur["dev"] = v, dev
    if cur:
        out.append(cur)
    for e in out:
        e["ongoing"] = e["end"] == now
        e["duration"] = (e["end"] - e["start"] + 1) * STEP_MIN
    return out


def find_episode(state: dict, inc: dict) -> dict:
    for e in episodes(state, inc["truck"], state["tick"]):
        if e["kind"] == inc["kind"] and e["start"] == inc["start"]:
            return e
    end = state["tick"]  # limits were changed afterwards: keep a usable fallback
    return {"truck": inc["truck"], "kind": inc["kind"], "start": inc["start"], "end": end,
            "peak": None, "ongoing": True, "duration": (end - inc["start"] + 1) * STEP_MIN}


# ----------------------------------------------------------- incidents ----
def sync_incidents(state: dict) -> None:
    """Open an incident when an episode lasts longer than the allowed time."""
    now = state["tick"]
    for truck, spec in TRUCKS.items():
        allowed = state["limits"][spec["product"]]["allowed"]
        for e in episodes(state, truck, now):
            if e["duration"] <= allowed:
                continue
            key = f"{truck}|{e['kind']}|{e['start']}"
            if key in state["incidents"]:
                continue
            state["counter"] += 1
            opened = e["start"] + allowed // STEP_MIN
            owner = OPS_POOL[(state["counter"] - 1) % len(OPS_POOL)]
            inc = {
                "id": f"INC-{state['counter']:03d}", "key": key, "truck": truck, "kind": e["kind"],
                "start": e["start"], "opened": opened, "owner": owner, "ack_tick": None,
                "ack_note": "", "decisions": {}, "status": "Open", "closed_tick": None,
            }
            state["incidents"][key] = inc
            what = "temperature out of range" if e["kind"] == "temp" else "no sensor data"
            log(state, "System", f"Opened {inc['id']} on {truck}: {what} longer than {allowed} min. "
                f"Owner assigned: {owner}.", tick=opened)


def escalation(state: dict, inc: dict) -> str:
    if inc["ack_tick"] is not None:
        return f"Acknowledged by {inc['owner']} at {clock(inc['ack_tick'])}"
    waited = (state["tick"] - inc["opened"]) * STEP_MIN
    if waited >= ESC_MANAGEMENT:
        return f"ESCALATED to management: no reply for {waited} min"
    if waited >= ESC_SUPERVISOR:
        return f"ESCALATED to supervisor: no reply for {waited} min"
    return f"Waiting for {inc['owner']} to acknowledge ({waited} min so far)"


def response_minutes(inc: dict):
    if inc["ack_tick"] is None:
        return None
    return (inc["ack_tick"] - inc["opened"]) * STEP_MIN


def acknowledge(state: dict, inc: dict, note: str) -> None:
    inc["ack_tick"] = state["tick"]
    inc["ack_note"] = note.strip()
    log(state, inc["owner"], f"Acknowledged {inc['id']}." + (f" Action: {note.strip()}" if note.strip() else ""))


# ------------------------------------------------------------- tracing ----
def exposure(state: dict, inc: dict) -> list[dict]:
    """Which batches were on the truck while it was out of range?"""
    now = state["tick"]
    ep = find_episode(state, inc)
    bs, be = ep["start"] * STEP_MIN, (ep["end"] + 1) * STEP_MIN
    allowed = state["limits"][TRUCKS[inc["truck"]]["product"]]["allowed"]
    rows = []
    for b in state["batches"]:
        if b["truck"] != inc["truck"]:
            continue
        on_start = b["loaded_tick"] * STEP_MIN
        on_end = b["delivered_tick"] * STEP_MIN if b["delivered_tick"] is not None else (now + 1) * STEP_MIN
        overlap = max(0, min(on_end, be) - max(on_start, bs))
        if inc["kind"] == "gap":
            status = CHECK if overlap > 0 else NOT
        elif overlap == 0:
            status = NOT
        elif overlap <= allowed:
            status = BRIEF
        else:
            status = OVER
        rows.append({"batch": b, "overlap": overlap, "status": status})
    return rows


def affected(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["status"] != NOT]


def close_blockers(state: dict, inc: dict) -> list[str]:
    out = []
    if inc["ack_tick"] is None:
        out.append("Operations has not acknowledged the incident yet")
    if find_episode(state, inc)["ongoing"]:
        out.append("the problem is still going on")
    for r in affected(exposure(state, inc)):
        d = inc["decisions"].get(r["batch"]["id"])
        if not d or d["decision"] == "Hold":
            out.append(f"{r['batch']['id']} still needs a final decision (Release or Reject)")
    return out


def save_decision(state: dict, inc: dict, batch: dict, decision: str, qty_rej: int, reason: str) -> None:
    inc["decisions"][batch["id"]] = {
        "decision": decision, "qty_rej": qty_rej if decision == "Reject" else 0,
        "reason": reason.strip(), "tick": state["tick"],
    }
    extra = f" ({qty_rej} crates)" if decision == "Reject" else ""
    log(state, "Quality team", f"{inc['id']}: {batch['id']} -> {decision}{extra}. {reason.strip()}".strip())


def close_incident(state: dict, inc: dict) -> None:
    inc["status"] = "Closed"
    inc["closed_tick"] = state["tick"]
    log(state, "Quality team", f"Closed {inc['id']}. Confirmed loss AED {incident_loss(inc, state):,}.")


def incident_loss(inc: dict, state: dict) -> int:
    total = 0
    for bid, d in inc["decisions"].items():
        if d["decision"] == "Reject":
            batch = next(b for b in state["batches"] if b["id"] == bid)
            total += d["qty_rej"] * UNIT_COST[batch["product"]]
    return total


def total_loss(state: dict) -> int:
    return sum(incident_loss(i, state) for i in state["incidents"].values())


# ---------------------------------------------------------------- time ----
def advance(state: dict, n: int) -> None:
    for _ in range(n):
        if state["tick"] >= MAX_TICK:
            break
        state["tick"] += 1
        if state["auto_driver"]:
            for b in state["batches"]:
                if b["delivered_tick"] is None and due_tick(b) <= state["tick"]:
                    b["delivered_tick"] = due_tick(b)
                    log(state, f"Driver {TRUCKS[b['truck']]['driver']}",
                        f"Delivered {b['id']} ({b['qty']} crates) to {customer(b)}.", tick=due_tick(b))
        sync_incidents(state)


def inject_fault(state: dict, truck: str, kind: str) -> None:
    state["faults"][truck] = {"type": kind, "start": state["tick"]}
    what = "cooling fault" if kind == "cooling" else "sensor dropout"
    log(state, "Demo control", f"Simulated {what} on {truck}.")
    sync_incidents(state)


def load_demo(state_holder: dict) -> dict:
    s = new_state()
    s["faults"]["TRK-01"] = {"type": "cooling", "start": 20}
    advance(s, 28)
    log(s, "Demo control", "Demo scenario loaded: TRK-01 cooling fault began at 07:40.", tick=20)
    return s


def book_batch(state: dict, truck: str, qty: int, stop: int) -> dict:
    n = len(state["batches"]) + 1
    b = {"id": f"B-{truck[-2:]}{n:02d}X", "truck": truck, "product": TRUCKS[truck]["product"],
         "qty": qty, "stop": stop, "loaded_tick": state["tick"], "delivered_tick": None}
    state["batches"].append(b)
    log(state, "Warehouse", f"Loaded {b['id']} ({qty} crates) on {truck} for {customer(b)}.")
    return b


# ------------------------------------------------------------ AI-style ----
def summary_text(state: dict, inc: dict) -> str:
    """Plain-language incident summary (template-based in this demo)."""
    ep = find_episode(state, inc)
    spec = TRUCKS[inc["truck"]]
    lim = state["limits"][spec["product"]]
    rows = exposure(state, inc)
    aff = affected(rows)
    clear = [r for r in rows if r["status"] == NOT]
    still = " It is still continuing." if ep["ongoing"] else ""
    if inc["kind"] == "temp":
        direction = "above" if (ep["peak"] or 0) > lim["max"] else "below"
        head = (f"{inc['truck']} ({spec['product']}) was {direction} its {lim['min']:g}-{lim['max']:g} °C range "
                f"from {clock(ep['start'])} for {ep['duration']} min, peaking at {ep['peak']:.1f} °C. "
                f"Allowed time outside the range is {lim['allowed']} min.{still}")
    else:
        head = (f"{inc['truck']} sent no temperature data from {clock(ep['start'])} for {ep['duration']} min, "
                f"so the real temperature in that time is unknown.{still}")
    clear_txt = (f"{len(clear)} batch(es) ({sum(r['batch']['qty'] for r in clear)} crates) were not on board "
                 f"during the problem and need no action." if clear else "Every batch on this truck was affected.")
    if aff:
        parts = ", ".join(f"{r['batch']['id']} ({r['status'].lower()}, {r['overlap']} min)" for r in aff)
        aff_txt = f"Quality should decide on: {parts}."
    else:
        aff_txt = "No batch needs a decision."
    return f"{head} {clear_txt} {aff_txt}"


def stats(state: dict) -> dict:
    incs = list(state["incidents"].values())
    resp = [response_minutes(i) for i in incs if i["ack_tick"] is not None]
    cleared = {}
    for i in incs:
        for r in exposure(state, i):
            if r["status"] == NOT:
                cleared[r["batch"]["id"]] = r["batch"]["qty"]
    decisions = [d["decision"] for i in incs for d in i["decisions"].values()]
    per_truck = {}
    for i in incs:
        per_truck[i["truck"]] = per_truck.get(i["truck"], 0) + 1
    return {
        "open": sum(1 for i in incs if i["status"] == "Open"),
        "closed": sum(1 for i in incs if i["status"] == "Closed"),
        "total": len(incs),
        "loss": total_loss(state),
        "avg_response": (sum(resp) / len(resp)) if resp else None,
        "cleared_crates": sum(cleared.values()),
        "cleared_batches": len(cleared),
        "decisions": {k: decisions.count(k) for k in ("Release", "Hold", "Reject")},
        "per_truck": per_truck,
        "unacknowledged": sum(1 for i in incs if i["ack_tick"] is None),
    }


def answer(state: dict, question: str) -> str:
    """Tiny rule-based helper for the demo. A real AI model replaces this later."""
    q = question.lower()
    s = stats(state)
    if s["total"] == 0:
        return "There are no incidents yet. Load the demo scenario or inject a fault, then ask again."
    if any(w in q for w in ("loss", "lost", "cost", "money", "aed")):
        return (f"Confirmed loss so far is AED {s['loss']:,}, from {s['decisions']['Reject']} rejected batch decision(s). "
                f"{s['open']} incident(s) are still open, so this can change.")
    if any(w in q for w in ("truck", "route", "worst", "most", "problem")):
        worst = max(s["per_truck"], key=s["per_truck"].get)
        return f"{worst} has the most incidents ({s['per_truck'][worst]}). Incidents per truck: " + \
               ", ".join(f"{k}: {v}" for k, v in sorted(s["per_truck"].items())) + "."
    if any(w in q for w in ("acknowledg", "response", "respond", "slow", "late", "escalat")):
        avg = "none acknowledged yet" if s["avg_response"] is None else f"{s['avg_response']:.0f} min on average"
        return f"Response time: {avg}. {s['unacknowledged']} incident(s) are still waiting for acknowledgement."
    if any(w in q for w in ("saved", "clear", "unaffected", "not affected", "safe", "unnecessary")):
        return (f"Tracing cleared {s['cleared_batches']} batch(es), {s['cleared_crates']} crates, as not affected. "
                "Without batch-level tracing the whole truck load might have been rejected.")
    if any(w in q for w in ("reject", "hold", "release", "decision", "quality")):
        d = s["decisions"]
        return f"Quality decisions so far: {d['Release']} released, {d['Hold']} on hold, {d['Reject']} rejected."
    if any(w in q for w in ("open", "incident", "how many", "status")):
        return f"{s['total']} incident(s): {s['open']} open and {s['closed']} closed."
    return ("I can answer about incidents, losses, trucks, response times, Quality decisions and stock cleared by "
            "tracing. Try: \"What is the total loss?\" or \"Which truck has the most problems?\"")
