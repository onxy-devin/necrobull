import json
import os
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])

INSTRUMENT = "BTC-USDT"  # Handelspaar bei OKX
INTERVALL = 60  # Sekunden


def hole_kurs():
    url = f"https://www.okx.com/api/v5/market/ticker?instId={INSTRUMENT}"
    anfrage = Request(url, headers={"User-Agent": "trading-bot/1.0"})
    with urlopen(anfrage, timeout=10) as antwort:
        daten = json.load(antwort)
    if daten.get("code") != "0":
        raise RuntimeError(daten.get("msg"))
    ticker = daten["data"][0]
    return float(ticker["last"]), float(ticker["vol24h"])


while True:
    try:
        preis, volumen = hole_kurs()
        jetzt = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        db.table("marktdaten").insert({
            "zeit": jetzt,
            "symbol": INSTRUMENT,
            "preis": preis,
            "volumen": volumen,
            "quelle": "okx",
            "erfasst_von": os.environ.get("USER", "unbekannt"),
        }).execute()
        print(jetzt, INSTRUMENT, preis)
    except Exception as fehler:
        print("Fehler:", fehler)
    time.sleep(INTERVALL)
