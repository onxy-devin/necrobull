import os
import subprocess
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])

zeilen = []
start = 0
while True:
    teil = (
        db.table("marktdaten")
        .select("zeit,preis")
        .eq("symbol", "BTC-USDT")
        .order("zeit")
        .range(start, start + 999)
        .execute()
        .data
    )
    zeilen += teil
    if len(teil) < 1000:
        break
    start += 1000

if not zeilen:
    raise SystemExit("Keine Daten gefunden.")

zeiten = [datetime.strptime(z["zeit"][:19], "%Y-%m-%dT%H:%M:%S") for z in zeilen]
preise = [float(z["preis"]) for z in zeilen]

print(f"Anzahl Messpunkte: {len(preise)}")
print(f"Von: {zeiten[0]} UTC")
print(f"Bis: {zeiten[-1]} UTC")
print(f"Niedrigster Preis: {min(preise):.1f}")
print(f"Höchster Preis: {max(preise):.1f}")
print(f"Durchschnitt: {sum(preise) / len(preise):.1f}")
print(f"Veränderung: {(preise[-1] / preise[0] - 1) * 100:.2f} %")

plt.figure(figsize=(10, 5))
plt.plot(zeiten, preise)
plt.title("BTC-USDT bei OKX")
plt.xlabel("Zeit (UTC)")
plt.ylabel("Preis")
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig("kursverlauf.png", dpi=150)
subprocess.run(["open", "kursverlauf.png"])
