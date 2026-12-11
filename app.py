"""Cold Chain Control Room: a prototype with SIMULATED data.

One app, six roles. Pick a role in the sidebar to see what that person sees.
Nothing here is a real sensor, ERP or customer record.
"""
import altair as alt
import pandas as pd
import streamlit as st

import sim

st.set_page_config(page_title="Cold Chain Control Room (Demo)", page_icon=":material/ac_unit:", layout="wide")


# ------------------------------------------------------------ passcode ----
def passcode_ok() -> bool:
    try:
        code = str(st.secrets.get("DEMO_PASSCODE", ""))
    except Exception:
        code = ""
    if not code or st.session_state.get("authed"):
        return True
    st.title("Cold Chain Control Room")
    entered = st.text_input("Access code", type="password")
    if entered:
        if entered == code:
            st.session_state["authed"] = True
            st.rerun()
        else:
            st.error("That code is not right.")
    return False


if not passcode_ok():
    st.stop()

if "sim" not in st.session_state:
    st.session_state["sim"] = sim.new_state()
S = st.session_state["sim"]

T0 = pd.Timestamp("2026-12-11 06:00")


def ts(tick: int) -> pd.Timestamp:
    return T0 + pd.Timedelta(minutes=tick * sim.STEP_MIN)


def df_show(df: pd.DataFrame) -> None:
    st.dataframe(df, hide_index=True, width="stretch")


# ---------------------------------------------------------------- pages ----
def page_guide():
    st.title("Cold Chain Control Room")
    st.caption("Prototype with simulated data. Trucks, sensors, customers, prices and temperature limits are made up.")
    st.markdown(
        "**The idea:** when a refrigerated truck goes out of temperature, find *only the batches that were "
        "actually on board*, make someone responsible, let Quality decide, and count the loss. "
        "**AI advises; the Quality team decides.**"
    )
    if st.button("Load demo scenario", type="primary", key="guide_load"):
        st.session_state["sim"] = sim.load_demo({})
        st.rerun()
    st.caption("Starts a cooling fault on TRK-01 at 07:40 and moves the clock to 08:20.")

    st.subheader("Try it in this order")
    st.markdown(
        "1. **Operations**: open *Incidents*. The system has already opened an incident and named an owner. "
        "Press **+15 min** in the sidebar without acknowledging and watch it escalate. Then acknowledge it.\n"
        "2. **Quality**: open *Quality review*. See which batches were on the truck during the problem and which "
        "were not. Read the AI summary, then choose Release, Hold or Reject for each affected batch.\n"
        "3. Move time forward (**Run to end of trip**) so the problem ends. Back in *Quality review*, finish the "
        "decisions and close the incident.\n"
        "4. **Management**: see the loss, response time and stock cleared by tracing. Ask the helper a question.\n"
        "5. **Warehouse / Driver / Admin**: see loading, delivery confirmation and set-up screens."
    )
    st.subheader("Who sees what")
    df_show(pd.DataFrame([
        ["Admin", "Users, trucks, sensors, products", "Admin setup, Live monitor"],
        ["Warehouse staff", "Record batches loaded on each truck", "Load trucks"],
        ["Driver", "Confirm each delivery", "Driver app"],
        ["Operations", "Acknowledge and act on incidents", "Incidents, Live monitor"],
        ["Quality team", "Set limits, decide Release / Hold / Reject", "Quality review"],
        ["Management", "Losses, response times, questions", "Overview, Live monitor"],
    ], columns=["Role", "What they do", "Pages"]))
    st.info("In the real system each person logs in with their own account. Here you switch roles in the sidebar.")


def truck_table() -> pd.DataFrame:
    rows = []
    for tid, spec in sim.TRUCKS.items():
        v = sim.reading(S, tid, S["tick"])
        on_board = [b for b in S["batches"] if b["truck"] == tid and b["delivered_tick"] is None]
        state = sim.status_of(S, tid)
        label = {"in range": "🟢 In range", "out of range": "🔴 Out of range", "no signal": "⚪ No signal"}[state]
        if not on_board:
            label = "✅ All delivered"
        lim = S["limits"][spec["product"]]
        rows.append({
            "Truck": tid, "Product": spec["product"], "Driver": spec["driver"],
            "Temperature": "no data" if v is None else f"{v:.1f} °C",
            "Allowed": f"{lim['min']:g} to {lim['max']:g} °C",
            "Status": label, "Crates on board": sum(b["qty"] for b in on_board),
        })
    return pd.DataFrame(rows)


def temp_chart(truck: str) -> alt.Chart:
    lim = S["limits"][sim.TRUCKS[truck]["product"]]
    rows = []
    for t in range(0, S["tick"] + 1):
        v = sim.reading(S, truck, t)
        out = v is not None and (v < lim["min"] or v > lim["max"])
        rows.append({"time": ts(t), "temp": v, "out": out})
    df = pd.DataFrame(rows)
    ydom = alt.Scale(domain=[9, 23])
    x = alt.X("time:T", title="Time", axis=alt.Axis(format="%H:%M"),
              scale=alt.Scale(domain=[ts(0), ts(sim.MAX_TICK)]))
    band = alt.Chart(pd.DataFrame({"lo": [lim["min"]], "hi": [lim["max"]]})).mark_rect(
        opacity=0.15, color="#2e7d32").encode(y=alt.Y("lo:Q", scale=ydom, title="°C"), y2="hi:Q")
    line = alt.Chart(df).mark_line(color="#1565c0").encode(x=x, y=alt.Y("temp:Q", scale=ydom))
    bad = alt.Chart(df[df["out"]]).mark_point(color="#c62828", filled=True, size=45).encode(
        x=x, y=alt.Y("temp:Q", scale=ydom))
    layers = [band, line, bad]
    drops = [{"time": ts(b["delivered_tick"]), "label": b["id"]} for b in S["batches"]
             if b["truck"] == truck and b["delivered_tick"] is not None]
    if drops:
        dd = pd.DataFrame(drops)
        layers.append(alt.Chart(dd).mark_rule(strokeDash=[4, 4], color="#757575").encode(x="time:T"))
        layers.append(alt.Chart(dd).mark_text(align="left", dx=3, dy=8, baseline="top", color="#555555").encode(
            x="time:T", y=alt.value(0), text="label:N"))
    return alt.layer(*layers).properties(height=300)


def map_frame() -> pd.DataFrame:
    rows = []
    for tid, spec in sim.TRUCKS.items():
        lat, lon = sim.position(tid, S["tick"])
        color = {"in range": "#2e7d32", "out of range": "#c62828", "no signal": "#757575"}[sim.status_of(S, tid)]
        rows.append({"lat": lat, "lon": lon, "color": color, "size": 700})
        for stop in spec["stops"]:
            rows.append({"lat": stop["lat"], "lon": stop["lon"], "color": "#90a4ae", "size": 180})
    return pd.DataFrame(rows)


def page_live():
    st.title("Live fleet monitor")
    auto = st.toggle("Auto-run time (every 2 seconds = 5 simulated minutes)", key="auto_run")

    @st.fragment(run_every=2 if auto else None)
    def body():
        if st.session_state.get("auto_run") and S["tick"] < sim.MAX_TICK:
            sim.advance(S, 1)
        st.caption(f"Simulated time {sim.clock(S['tick'])}. Big dots are trucks (green in range, red out of range, "
                   "grey no signal). Small dots are customers.")
        left, right = st.columns([3, 2])
        with left:
            st.map(map_frame(), latitude="lat", longitude="lon", color="color", size="size", height=330)
        with right:
            df_show(truck_table())
        truck = st.selectbox("Temperature history", list(sim.TRUCKS), key="live_truck")
        st.altair_chart(temp_chart(truck), width="stretch")
        st.caption("Green band = allowed range. Red dots = outside it. Dashed lines = deliveries. "
                   "The short spikes at stops are door openings, so they are logged but do not raise incidents.")

    body()


def page_driver():
    st.title("Driver app")
    truck = st.selectbox("Truck", list(sim.TRUCKS), key="drv_truck")
    spec = sim.TRUCKS[truck]
    st.write(f"Driver **{spec['driver']}** · {spec['product']} · simulated time **{sim.clock(S['tick'])}**")
    state = sim.status_of(S, truck)
    v = sim.reading(S, truck, S["tick"])
    if state == "out of range":
        st.error(f"Temperature alert: {v:.1f} °C is outside the allowed range. Operations has been told.")
    elif state == "no signal":
        st.warning("The truck sensor is not sending data. Operations has been told.")
    else:
        st.success(f"Temperature OK: {v:.1f} °C")
    rows = []
    for b in sorted((b for b in S["batches"] if b["truck"] == truck), key=sim.due_tick):
        rows.append({
            "Batch": b["id"], "Customer": sim.customer(b), "Crates": b["qty"],
            "Due": sim.clock(sim.due_tick(b)),
            "Delivered": sim.clock(b["delivered_tick"]) if b["delivered_tick"] is not None else "not yet",
        })
    df_show(pd.DataFrame(rows))
    pending = [b for b in S["batches"] if b["truck"] == truck and b["delivered_tick"] is None]
    pending.sort(key=sim.due_tick)
    if pending and sim.due_tick(pending[0]) <= S["tick"]:
        b = pending[0]
        if st.button(f"Confirm delivery of {b['id']} to {sim.customer(b)}", type="primary", key="drv_confirm"):
            b["delivered_tick"] = S["tick"]
            sim.log(S, f"Driver {spec['driver']}", f"Delivered {b['id']} ({b['qty']} crates) to {sim.customer(b)}.")
            st.rerun()
    elif pending:
        st.caption(f"Next stop: {sim.customer(pending[0])} at {sim.clock(sim.due_tick(pending[0]))}.")
    else:
        st.caption("All deliveries done.")
    if S["auto_driver"]:
        st.caption("Demo setting: deliveries are confirmed automatically on schedule. "
                   "Switch this off in the sidebar to confirm them yourself.")


def page_warehouse():
    st.title("Load trucks")
    st.caption("Each batch loaded on a truck is recorded here. Tracing depends on this record being right.")
    rows = []
    for b in sorted(S["batches"], key=lambda b: (b["truck"], sim.due_tick(b))):
        rows.append({
            "Truck": b["truck"], "Batch": b["id"], "Product": b["product"], "Crates": b["qty"],
            "Customer": sim.customer(b), "Loaded": sim.clock(b["loaded_tick"]),
            "Status": "Delivered " + sim.clock(b["delivered_tick"]) if b["delivered_tick"] is not None else "On board",
        })
    df_show(pd.DataFrame(rows))
    st.subheader("Load an extra batch")
    truck = st.selectbox("Truck", list(sim.TRUCKS), key="wh_truck")
    stops = [(i, s) for i, s in enumerate(sim.TRUCKS[truck]["stops"]) if s["tick"] > S["tick"]]
    if not stops:
        st.info("This truck has no remaining stops.")
        return
    with st.form("wh_form"):
        stop = st.selectbox("Delivery stop", stops, format_func=lambda x: f"{x[1]['name']} (due {sim.clock(x[1]['tick'])})")
        qty = st.number_input("Crates", min_value=1, max_value=200, value=20)
        if st.form_submit_button("Record loading"):
            b = sim.book_batch(S, truck, int(qty), stop[0])
            st.success(f"Recorded {b['id']} on {truck} at {sim.clock(S['tick'])}.")


def page_admin():
    st.title("Admin setup")
    st.caption("Admin adds users, trucks, sensors and products. In this demo the lists are fixed examples.")
    st.subheader("Users and roles")
    df_show(pd.DataFrame([
        ["Anita", "Admin"], ["Kamal", "Warehouse staff"], ["Rashid, Imran, Suresh", "Driver"],
        ["Fatima, Omar", "Operations"], ["Dr. Layla", "Quality team"], ["Mr. Hassan", "Management"],
    ], columns=["Person (made up)", "Role"]))
    st.subheader("Trucks and sensors")
    df_show(pd.DataFrame([{
        "Truck": tid, "Product": s["product"], "Driver": s["driver"],
        "Fitted with": "2 temperature probes, door sensor, GPS gateway", "Stops": len(s["stops"]),
    } for tid, s in sim.TRUCKS.items()]))
    st.subheader("Products")
    df_show(pd.DataFrame([{
        "Product": p, "Unit value (AED per crate, example)": sim.UNIT_COST[p],
        "Limits": f"{l['min']:g} to {l['max']:g} °C, {l['allowed']} min allowed (set by Quality)",
    } for p, l in S["limits"].items()]))


def incident_label(i: dict) -> str:
    kind = "temperature" if i["kind"] == "temp" else "no sensor data"
    return f"{i['id']} · {i['truck']} · {kind} · {i['status']}"


def page_ops():
    st.title("Incidents")
    st.caption(f"Simulated time {sim.clock(S['tick'])}. An incident opens when a truck stays out of range, or silent, "
               "for longer than the allowed time. If nobody acknowledges, it escalates.")
    incs = sorted(S["incidents"].values(), key=lambda i: (i["status"] != "Open", i["opened"]))
    if not incs:
        st.success("No incidents. Use *Load demo scenario* or inject a fault from the sidebar.")
    for inc in incs:
        with st.expander(incident_label(inc), expanded=inc["status"] == "Open"):
            st.write(f"Opened at **{sim.clock(inc['opened'])}** · Owner: **{inc['owner']}**")
            msg = sim.escalation(S, inc)
            (st.error if msg.startswith("ESCALATED") else st.info if inc["ack_tick"] is None else st.success)(msg)
            if inc["ack_tick"] is None:
                note = st.text_input("Action taken (optional)", key=f"note_{inc['id']}",
                                     placeholder="e.g. Called the driver to check the cooling unit")
                if st.button("Acknowledge", key=f"ack_{inc['id']}", type="primary"):
                    sim.acknowledge(S, inc, note)
                    st.rerun()
            elif inc["ack_note"]:
                st.write(f"Action: {inc['ack_note']}")
    quiet = []
    for tid in sim.TRUCKS:
        allowed = S["limits"][sim.TRUCKS[tid]["product"]]["allowed"]
        for e in sim.episodes(S, tid, S["tick"]):
            if e["kind"] == "temp" and e["duration"] <= allowed:
                quiet.append({"Truck": tid, "Time": sim.clock(e["start"]), "Minutes": e["duration"],
                              "Result": "Logged only (short, like a door opening)"})
    if quiet:
        st.subheader("Short blips, no incident raised")
        df_show(pd.DataFrame(quiet))


def page_quality():
    st.title("Quality review")
    tab_review, tab_limits = st.tabs(["Review incidents", "Temperature limits"])
    with tab_limits:
        st.caption("Limits are examples for the demo. In the real project the Quality team approves them per product.")
        with st.form("limits_form"):
            new = {}
            for p, l in S["limits"].items():
                st.markdown(f"**{p}**")
                c1, c2, c3 = st.columns(3)
                lo = c1.number_input("Lowest °C", value=float(l["min"]), step=0.5, key=f"lo_{p}")
                hi = c2.number_input("Highest °C", value=float(l["max"]), step=0.5, key=f"hi_{p}")
                al = c3.number_input("Minutes allowed outside", value=int(l["allowed"]), step=5, min_value=5, key=f"al_{p}")
                new[p] = {"min": lo, "max": hi, "allowed": int(al)}
            if st.form_submit_button("Save limits"):
                S["limits"] = new
                sim.log(S, "Quality team", "Updated temperature limits.")
                sim.sync_incidents(S)
                st.rerun()
    with tab_review:
        incs = sorted(S["incidents"].values(), key=lambda i: (i["status"] != "Open", i["opened"]))
        if not incs:
            st.success("No incidents to review.")
            return
        by_id = {i["id"]: i for i in incs}
        pick = st.selectbox("Incident", list(by_id), format_func=lambda k: incident_label(by_id[k]), key="q_inc")
        review_incident(by_id[pick])


def review_incident(inc: dict) -> None:
    rows = sim.exposure(S, inc)
    aff = sim.affected(rows)
    st.markdown("#### AI summary")
    st.info(sim.summary_text(S, inc))
    st.caption("Demo summary built from the data by a template. A real AI model would write this later. "
               "It only advises; the decision below is the Quality team's.")
    st.markdown("#### Which batches were on the truck?")
    df_show(pd.DataFrame([{
        "Batch": r["batch"]["id"], "Crates": r["batch"]["qty"], "Customer": sim.customer(r["batch"]),
        "Loaded": sim.clock(r["batch"]["loaded_tick"]),
        "Left the truck": sim.clock(r["batch"]["delivered_tick"]) if r["batch"]["delivered_tick"] is not None else "still on board",
        "Minutes exposed": r["overlap"], "Result": r["status"],
    } for r in rows]))
    if inc["status"] == "Closed":
        st.success(f"Closed at {sim.clock(inc['closed_tick'])}. Confirmed loss: AED {sim.incident_loss(inc, S):,}.")
    if not aff:
        st.write("No batch needs a decision.")
    else:
        st.markdown("#### Decide")
        with st.form(f"form_{inc['id']}"):
            inputs = []
            for r in aff:
                b = r["batch"]
                saved = inc["decisions"].get(b["id"])
                st.markdown(f"**{b['id']}** · {b['qty']} crates · {r['status']} ({r['overlap']} min)")
                c1, c2, c3 = st.columns([3, 1, 3])
                idx = ["Release", "Hold", "Reject"].index(saved["decision"]) if saved else None
                dec = c1.radio("Decision", ["Release", "Hold", "Reject"], index=idx, horizontal=True,
                               key=f"dec_{inc['id']}_{b['id']}", label_visibility="collapsed")
                qty = c2.number_input("Crates rejected", 0, b["qty"], value=saved["qty_rej"] if saved and saved["qty_rej"] else b["qty"],
                                      key=f"qty_{inc['id']}_{b['id']}")
                why = c3.text_input("Reason", value=saved["reason"] if saved else "", key=f"why_{inc['id']}_{b['id']}")
                inputs.append((b, dec, int(qty), why))
            if st.form_submit_button("Save decisions", disabled=inc["status"] == "Closed"):
                for b, dec, qty, why in inputs:
                    if dec:
                        sim.save_decision(S, inc, b, dec, qty, why)
                st.rerun()
    if inc["status"] == "Open":
        blockers = sim.close_blockers(S, inc)
        if blockers:
            st.caption("To close this incident: " + "; ".join(blockers) + ".")
        if st.button("Close incident and record loss", disabled=bool(blockers), type="primary", key=f"close_{inc['id']}"):
            sim.close_incident(S, inc)
            st.rerun()


def page_mgmt():
    st.title("Management overview")
    s = sim.stats(S)
    c = st.columns(5)
    c[0].metric("Open incidents", s["open"])
    c[1].metric("Closed incidents", s["closed"])
    c[2].metric("Confirmed loss", f"AED {s['loss']:,}")
    c[3].metric("Avg response", "n/a" if s["avg_response"] is None else f"{s['avg_response']:.0f} min")
    c[4].metric("Stock cleared by tracing", f"{s['cleared_crates']} crates")
    st.caption("'Stock cleared by tracing' is stock on a truck with an incident that was not on board during it, "
               "so it did not need rejecting.")

    st.subheader("Ask a question")
    st.caption("Demo helper using simple rules on the data. A real AI model would answer free-form questions later.")
    q = st.text_input("Your question", key="mgmt_q", placeholder="e.g. What is the total loss?")
    cols = st.columns(3)
    for col, text in zip(cols, ["How many incidents are open?", "What is the total loss?", "Which truck has the most problems?"]):
        if col.button(text, key=f"sugg_{text}"):
            q = text
    if q:
        st.markdown(f"**{q}**")
        st.write(sim.answer(S, q))

    st.subheader("Incidents")
    if S["incidents"]:
        df_show(pd.DataFrame([{
            "Incident": i["id"], "Truck": i["truck"], "Opened": sim.clock(i["opened"]), "Owner": i["owner"],
            "Response (min)": sim.response_minutes(i), "Status": i["status"], "Loss (AED)": sim.incident_loss(i, S),
        } for i in S["incidents"].values()]))
    else:
        st.write("No incidents yet.")
    st.subheader("Who did what (audit trail)")
    if S["log"]:
        df_show(pd.DataFrame([{"Time": sim.clock(e["tick"]), "Who": e["who"], "What": e["text"]}
                              for e in sorted(S["log"], key=lambda e: e["tick"])]))
    else:
        st.write("Nothing recorded yet.")


# ------------------------------------------------------------- sidebar ----
PAGES = {
    "guide": st.Page(page_guide, title="Demo guide", icon=":material/map:", url_path="guide", default=True),
    "live": st.Page(page_live, title="Live monitor", icon=":material/monitoring:", url_path="live"),
    "driver": st.Page(page_driver, title="Driver app", icon=":material/local_shipping:", url_path="driver"),
    "warehouse": st.Page(page_warehouse, title="Load trucks", icon=":material/inventory_2:", url_path="load"),
    "admin": st.Page(page_admin, title="Admin setup", icon=":material/settings:", url_path="admin"),
    "ops": st.Page(page_ops, title="Incidents", icon=":material/notifications_active:", url_path="incidents"),
    "quality": st.Page(page_quality, title="Quality review", icon=":material/fact_check:", url_path="quality"),
    "mgmt": st.Page(page_mgmt, title="Overview", icon=":material/dashboard:", url_path="overview"),
}
ROLES = {
    "Admin": ["guide", "admin", "live"],
    "Warehouse staff": ["guide", "warehouse"],
    "Driver": ["guide", "driver"],
    "Operations": ["guide", "ops", "live"],
    "Quality team": ["guide", "quality"],
    "Management": ["guide", "mgmt", "live"],
}

with st.sidebar:
    role = st.selectbox("I am the...", list(ROLES), index=3, key="role")
    st.divider()
    st.subheader("Demo controls")
    st.metric("Simulated time", sim.clock(S["tick"]), help="A 4-hour delivery run, 06:00 to 09:55")
    c1, c2 = st.columns(2)
    if c1.button("+15 min", width="stretch"):
        sim.advance(S, 3)
    if c2.button("+1 hour", width="stretch"):
        sim.advance(S, 12)
    if st.button("Run to end of trip", width="stretch"):
        sim.advance(S, sim.MAX_TICK)
    with st.expander("Inject a fault"):
        f_truck = st.selectbox("Truck", list(sim.TRUCKS), key="f_truck")
        f_kind = st.radio("Fault", ["cooling", "gap"], format_func=lambda k: "Cooling fault" if k == "cooling" else "Sensor dropout",
                          key="f_kind")
        if st.button("Start fault now", width="stretch"):
            sim.inject_fault(S, f_truck, f_kind)
    S["auto_driver"] = st.toggle("Deliveries confirm automatically", value=S["auto_driver"])
    if st.button("Load demo scenario", width="stretch", type="primary", key="side_load"):
        st.session_state["sim"] = sim.load_demo({})
        st.rerun()
    if st.button("Reset", width="stretch"):
        st.session_state["sim"] = sim.new_state()
        st.rerun()
    st.caption("All data is simulated.")

nav = st.navigation([PAGES[k] for k in ROLES[role]])
nav.run()
