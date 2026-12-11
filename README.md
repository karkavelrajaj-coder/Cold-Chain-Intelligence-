# Cold Chain Control Room: demo prototype

A clickable demo of the Cold Chain Intelligence Platform flow. **All data is simulated.**
Trucks, sensors, customers, prices and temperature limits are made up. There is no database,
no real sensor, and no real AI model. It shows the *flow, screens and roles*, not the final technology.

## What it shows
- Six roles in one app: Admin, Warehouse staff, Driver, Operations, Quality team, Management
- A simulated 4-hour delivery run with 3 trucks and a live map and temperature chart
- A cooling fault opens an incident, names an owner and escalates if nobody responds
- Batch tracing: only batches that were on the truck during the problem are flagged
- Quality decides Release / Hold / Reject, closes the incident, and the loss is counted
- A "needs checking" result when the sensor goes silent (never treated as safe)
- A demo "AI" summary and question helper (rule-based; a real model comes later)

## Run it on your computer
```
pip install -r requirements.txt
streamlit run app.py
```

## Deploy free on Streamlit Community Cloud
1. Create a GitHub repository and upload all files in this folder (keep `.streamlit/config.toml`).
2. Go to https://share.streamlit.io, sign in with GitHub, press **Create app**.
3. Choose the repository, branch `main`, main file `app.py`. Press **Deploy**.
4. Optional access code: open the app's **Settings > Secrets** and add
   `DEMO_PASSCODE = "choose-a-code"`. Visitors then need that code.
   For a private link instead, set the app to private under **Settings > Sharing**
   (the free plan allows one private app).

## Before the CEO demo
- Free apps go to sleep after a period with no visitors. Open the link about 10 minutes
  before the meeting so it is awake. If it shows a "wake up" button, press it.
- Each browser session has its own copy of the simulation. **Reset** or **Load demo scenario**
  in the sidebar starts clean.

## Files
- `app.py`: screens and roles
- `sim.py`: the simulation and business rules (no Streamlit inside, so it can be tested alone)
- `requirements.txt`, `.streamlit/config.toml`, `.gitignore`
