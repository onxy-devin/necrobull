"""Signal-Waechter: beobachtet BTC-USDT (Tabelle marktdaten) und schickt per ntfy einen Alarm,
wenn Long oder Short mindestens 4 % Gewinn bis zum Ziel und R:R ab 2 hat (Version 9, 15-Minuten-Chart, nur Supabase-Daten).
Nur Paper Trading. Keine Anlageberatung.
Aufruf: python bot/signal_alarm.py            (normal, vom Zeitplan)
        python bot/signal_alarm.py --zeigen   (nur anzeigen, nichts senden)
        python bot/signal_alarm.py --test     (Testnachricht senden)"""
import json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from supabase import create_client
import papierkonto

PROJ = Path(__file__).resolve().parent.parent
VAULT = Path(os.path.expanduser("~/Projekte/obsidian-vault"))
STATUS = PROJ / "signal_status.json"
SYMBOL = "BTC-USDT"
TZ = ZoneInfo("Europe/Berlin")
MIN_RR = 2.0          # Alarm erst ab diesem Chance-Risiko-Verhaeltnis
MIN_GEWINN_PCT = 4.0  # Alarm nur, wenn das Ziel mindestens so viele Prozent entfernt ist
ZIEL_TAGE = 7         # Ziel = Hoch/Tief der letzten 7 Tage (aus Supabase)
KERZE = 900           # 15-Minuten-Kerzen (Analyse im 15-Minuten-Chart)
PAUSE_MIN = 60        # gleiche Richtung hoechstens alle 60 Minuten
DATEN_ALT_MIN = 10    # Warnung, wenn so lange keine neuen Kurse kommen

load_dotenv(PROJ / ".env")
TOPIC = os.environ.get("NTFY_TOPIC", "")


NY = ZoneInfo("America/New_York")


def boerse_offen():
    """US-Boerse: Mo-Fr 9:30-16:00 New Yorker Zeit (im Winter 15:30-22:00 Berlin, Sommerzeit wird automatisch beachtet)."""
    n = datetime.now(NY)
    return n.weekday() < 5 and (n.hour, n.minute) >= (9, 30) and n.hour < 16


def senden(titel, text, prio="4", tags=""):
    if not TOPIC:
        print("NTFY_TOPIC fehlt in .env"); return
    req = urllib.request.Request("https://ntfy.sh/" + TOPIC, data=text.encode("utf-8"), method="POST")
    req.add_header("Title", titel)
    req.add_header("Priority", prio)
    if tags:
        req.add_header("Tags", tags)
    urllib.request.urlopen(req, timeout=15).read()


def lade_ticks():
    db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    ab = (datetime.now(timezone.utc) - timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ")
    zeilen, off = [], 0
    while True:
        teil = (db.table("marktdaten").select("zeit,preis").eq("symbol", SYMBOL)
                .gte("zeit", ab).order("zeit").range(off, off + 999).execute().data)
        zeilen += teil
        if len(teil) < 1000:
            break
        off += 1000
    return [(datetime.fromisoformat(z["zeit"]).timestamp(), float(z["preis"])) for z in zeilen]


def gross_aus_supabase(ticks):
    """Grosses Bild nur aus eigenen Supabase-Daten (OKX blockt direkte Anfragen vom Mac):
    Hoch/Tief der letzten 7 Tage und Stunden-Schlusskurse fuer den grossen Trend."""
    hoch = tief = None
    try:
        db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
        ab = (datetime.now(timezone.utc) - timedelta(days=ZIEL_TAGE)).strftime("%Y-%m-%dT%H:%M:%SZ")
        q = lambda absteigend: (db.table("marktdaten").select("preis").eq("symbol", SYMBOL).gte("zeit", ab)
                                .order("preis", desc=absteigend).limit(1).execute().data)
        hoch, tief = float(q(True)[0]["preis"]), float(q(False)[0]["preis"])
    except Exception as e:
        print("7-Tage-Hoch/Tief nicht lesbar:", e)
    stunden = {}
    for t, p in ticks:
        stunden[int(t // 3600)] = p        # letzter Kurs jeder Stunde
    c = [stunden[k] for k in sorted(stunden)][:-1]
    if hoch is None:
        hoch, tief = max(p for _, p in ticks), min(p for _, p in ticks)
    return {"hoch": hoch, "tief": tief, "c": c}


def okx_15min():
    """Nicht mehr genutzt: OKX blockt direkte Anfragen vom Mac. 15-Minuten-Kerzen kommen aus Supabase."""
    return None, None


def kerzen(ticks):
    k = {}
    for t, p in ticks:
        b = int(t // KERZE)
        if b not in k:
            k[b] = [p, p, p, p]            # open, high, low, close
        else:
            k[b][1] = max(k[b][1], p); k[b][2] = min(k[b][2], p); k[b][3] = p
    return [k[b] for b in sorted(k)]


def ema(werte, n):
    a, e, out = 2.0 / (n + 1), werte[0], []
    for w in werte:
        e = a * w + (1 - a) * e
        out.append(e)
    return out


def analyse(ticks, gross=None, k15=None, preis15=None):
    k = k15 if k15 else kerzen(ticks)[:-1]   # nur abgeschlossene 15-Minuten-Kerzen
    if len(k) < 70:
        return None, "Zu wenig Daten (%d Kerzen)" % len(k)
    preis = preis15 if (k15 and preis15) else ticks[-1][1]
    c = [x[3] for x in k]; h = [x[1] for x in k]; l = [x[2] for x in k]
    e20, e60 = ema(c, 20), ema(c, 60)
    tr = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(k))]
    atr = sum(tr[-14:]) / 14.0
    if gross is None:   # OKX nicht erreichbar: Hoch/Tief der vorhandenen 24 Stunden
        gross = {"hoch": max(h), "tief": min(l), "c": []}
    hoch, tief = gross["hoch"], gross["tief"]
    gc = gross["c"]
    if len(gc) >= 60:
        g20, g60 = ema(gc, 20)[-1], ema(gc, 60)[-1]
        trend_gross = "aufwaerts" if g20 > g60 else "abwaerts"
    else:
        trend_gross = "unbekannt"
    platz_up, platz_dn = 100 * (hoch - preis) / preis, 100 * (preis - tief) / preis
    info = {"preis": preis, "ema20": e20[-1], "ema60": e60[-1], "atr": atr,
            "trend": "aufwaerts" if e20[-1] > e60[-1] else "abwaerts", "trend_gross": trend_gross,
            "hoch7": hoch, "tief7": tief, "platz_up": platz_up, "platz_dn": platz_dn}
    long_erlaubt = platz_up >= MIN_GEWINN_PCT and trend_gross != "abwaerts"
    short_erlaubt = platz_dn >= MIN_GEWINN_PCT and trend_gross != "aufwaerts"

    gap = e20[-1] - e60[-1]
    rate = (e20[-1] - e20[-2]) - (e60[-1] - e60[-2])
    vor = None
    if gap < 0 and rate > 0 and -gap / rate <= 1.0:
        vor = ("LONG", "EMA20 kreuzt im 15-Minuten-Chart bald nach oben")
    elif gap > 0 and rate < 0 and gap / -rate <= 1.0:
        vor = ("SHORT", "EMA20 kreuzt im 15-Minuten-Chart bald nach unten")
    elif gap > 0 and 0.3 * atr < preis - e20[-1] <= atr and preis < c[-1]:
        vor = ("LONG", "Kurs faellt zurueck auf EMA20 (Ruecksetzer naht)")
    elif gap < 0 and 0.3 * atr < e20[-1] - preis <= atr and preis > c[-1]:
        vor = ("SHORT", "Kurs steigt zurueck auf EMA20 (Ruecksetzer naht)")
    if vor and ((vor[0] == "LONG" and long_erlaubt) or (vor[0] == "SHORT" and short_erlaubt)):
        info["vor"], info["vor_grund"] = vor

    cross_up = e20[-1] > e60[-1] and any(e20[-i] <= e60[-i] for i in (2, 3, 4))
    cross_dn = e20[-1] < e60[-1] and any(e20[-i] >= e60[-i] for i in (2, 3, 4))
    nah_up = min(l[-3:]) <= e20[-1] + 0.3 * atr
    nah_dn = max(h[-3:]) >= e20[-1] - 0.3 * atr
    long_ok = (cross_up or (e20[-1] > e60[-1] and nah_up and preis > e20[-1])) and preis > c[-1]
    short_ok = (cross_dn or (e20[-1] < e60[-1] and nah_dn and preis < e20[-1])) and preis < c[-1]

    sig = None
    if long_ok and not long_erlaubt:
        return info, "Long-Setup, aber Ziel nur %.1f %% entfernt oder grosser Trend abwaerts" % platz_up
    if short_ok and not short_erlaubt:
        return info, "Short-Setup, aber Ziel nur %.1f %% entfernt oder grosser Trend aufwaerts" % platz_dn
    if long_ok:
        stop = min(min(l[-6:]), preis - atr)
        risiko = preis - stop
        sig = ("LONG", stop, hoch, risiko, hoch - preis, "Kreuzung" if cross_up else "Ruecksetzer im Aufwaertstrend")
    elif short_ok:
        stop = max(max(h[-6:]), preis + atr)
        risiko = stop - preis
        sig = ("SHORT", stop, tief, risiko, preis - tief, "Kreuzung" if cross_dn else "Ruecksetzer im Abwaertstrend")
    if not sig:
        return info, "Kein Setup"
    richtung, stop, ziel, risiko, gewinn, grund = sig
    if risiko < 0.5 * atr or risiko / preis < 0.0015:
        return info, "Setup, aber Stop zu eng (Gebuehren frassen den Gewinn)"
    info.update(richtung=richtung, stop=stop, ziel=ziel, rr=gewinn / risiko,
                risiko_pct=100 * risiko / preis, gewinn_pct=100 * gewinn / preis, grund=grund)
    return info, "Setup"


def lage_schreiben(i, was, ticks):
    """Schreibt die aktuelle Lage als Notiz in Obsidian (Signale/Aktuelle-Lage.md)."""
    journal_datei()
    ordner = VAULT / "Signale"
    z = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    zeilen = ["---", "tags: [signale, btc]", "---", "# Aktuelle Lage BTC-USDT", "",
              "Teil von [[Trading-Bot]] - Paper Trading, keine Anlageberatung.", "",
              "Stand: **%s** (Berlin), wird jede Minute erneuert." % z,
              "Handy-Alarme nur waehrend der US-Boerse (Mo-Fr 15:30-22:00 Berlin). Jetzt: **%s**." % ("aktiv" if boerse_offen() else "pausiert"), ""]
    if i:
        zeilen += ["| | |", "|---|---|",
                   "| Preis | %.1f |" % i["preis"],
                   "| Trend | %s |" % i["trend"],
                   "| EMA20 / EMA60 | %.1f / %.1f |" % (i["ema20"], i["ema60"]),
                   "| Zeitebene | 15-Minuten-Chart |",
                   "| Schwankung (ATR, 15 Min) | %.1f |" % i["atr"],
                   "| Grosser Trend (1 Std) | %s |" % i["trend_gross"],
                   "| 7-Tage-Hoch / Abstand | %.1f / %.1f %% |" % (i["hoch7"], i["platz_up"]),
                   "| 7-Tage-Tief / Abstand | %.1f / %.1f %% |" % (i["tief7"], i["platz_dn"]), ""]
    if i and "richtung" in i:
        zeilen += ["## Setup: %s" % i["richtung"], "",
                   "- Einstieg %.1f, Stop %.1f, Ziel %.1f" % (i["preis"], i["stop"], i["ziel"]),
                   "- R:R %.1f (Risiko %.2f %%, Chance %.2f %%)" % (i["rr"], i["risiko_pct"], i["gewinn_pct"]),
                   "- Grund: %s" % i["grund"],
                   "- Alarm aufs Handy ab R:R %.1f und mindestens %.0f %% Gewinn bis zum Ziel" % (MIN_RR, MIN_GEWINN_PCT), ""]
    else:
        zeilen += ["## Kein Setup", "", "Status: %s" % was, ""]
        if i and i.get("vor"):
            zeilen += ["Vorwarnung %s: %s" % (i["vor"], i["vor_grund"]), ""]
    zeilen += ["## Journal", "", "![[Signal-Journal]]", ""]
    neu = "\n".join(zeilen)
    f = ordner / "Aktuelle-Lage.md"
    try:
        if f.exists() and f.read_text(encoding="utf-8") == neu:
            return
    except Exception:
        pass
    f.write_text(neu, encoding="utf-8")


def status_lesen():
    try:
        return json.loads(STATUS.read_text())
    except Exception:
        return {}


def journal_datei():
    ordner = VAULT / "Signale"; ordner.mkdir(parents=True, exist_ok=True)
    f = ordner / "Signal-Journal.md"
    if not f.exists():
        f.write_text("---\ntags: [signale, btc]\n---\n# Signal-Journal\n\nTeil von [[Trading-Bot]]. Paper Trading, keine Anlageberatung.\n\n"
                     "| Zeit | Richtung | Einstieg | Stop | Ziel | R:R | Grund |\n|---|---|---|---|---|---|---|\n", encoding="utf-8")
    return f


def journal(i):
    f = journal_datei()
    z = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    with f.open("a", encoding="utf-8") as fh:
        fh.write("| %s | %s | %.1f | %.1f | %.1f | %.1f | %s |\n" % (z, i["richtung"], i["preis"], i["stop"], i["ziel"], i["rr"], i["grund"]))


def warum(i):
    kreuz = i["grund"] == "Kreuzung"
    if i["richtung"] == "LONG":
        return ("Der schnelle Durchschnitt ist gerade ueber den langsamen gestiegen, der Trend dreht nach oben."
                if kreuz else "Der Kurs ist im Aufwaertstrend auf den Durchschnitt zurueckgefallen und steigt wieder.")
    return ("Der schnelle Durchschnitt ist gerade unter den langsamen gefallen, der Trend dreht nach unten."
            if kreuz else "Der Kurs ist im Abwaertstrend auf den Durchschnitt gestiegen und faellt wieder.")


def main():
    if "--test" in sys.argv:
        senden("BTC Test", "Test: Der Signal-Waechter laeuft.", "4", "white_check_mark"); print("Test gesendet."); return
    if "--probe" in sys.argv:
        t = lade_ticks(); i, _ = analyse(t, gross_aus_supabase(t))
        if not i:
            print("Zu wenig Daten fuer die Probe."); return
        p, a = i["preis"], i["atr"]
        stop, ziel = p - a, p * 1.045
        i.update(richtung="LONG", grund="Kreuzung", stop=stop, ziel=ziel, rr=(ziel - p) / a,
                 risiko_pct=100 * a / p, gewinn_pct=4.5)
        senden("BTC Vorwarnung LONG (TEST)",
               "TEST. Vorwarnung LONG: EMA20 kreuzt im 15-Minuten-Chart bald nach oben.\nIn den naechsten ca. 15 Minuten koennte ein Signal kommen. Noch nicht einsteigen, warte auf den Alarm.\nPaper Trading, keine Anlageberatung.",
               "3", "hourglass_flowing_sand")
        senden("BTC Signal LONG +4.5 % (TEST)",
               ("TEST. LONG: Einstieg %.0f, Stop %.0f, Ziel %.0f\nR:R %.1f (Risiko %.2f %%, moeglicher Gewinn %.1f %%)\nWarum: %s\n"
                "Paper Trading, keine Anlageberatung.") % (p, stop, ziel, i["rr"], i["risiko_pct"], i["gewinn_pct"], warum(i)),
               "4", "chart_with_upwards_trend")
        print("Probe gesendet (2 Nachrichten)."); return
    ticks = lade_ticks()
    jetzt = time.time(); st = status_lesen()
    if not ticks or jetzt - ticks[-1][0] > DATEN_ALT_MIN * 60:
        alter = int((jetzt - ticks[-1][0]) / 60) if ticks else -1
        print("Daten veraltet (Minuten): %d" % alter)
        if "--zeigen" not in sys.argv and boerse_offen() and jetzt - st.get("warn", 0) > 3600:
            senden("BTC Datenluecke", "Seit %d Minuten kommen keine neuen Kurse in Supabase." % alter, "5", "warning")
            st["warn"] = jetzt; STATUS.write_text(json.dumps(st))
        return
    if "--zeigen" not in sys.argv:
        try:
            m = papierkonto.pruefe(ticks)
            if m: print(m)
        except Exception as e:
            print("Papierkonto (pruefe) Fehler:", e)
    i, was = analyse(ticks, gross_aus_supabase(ticks))
    print(datetime.now(TZ).strftime("%H:%M"), was, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in (i or {}).items()})
    if "--zeigen" not in sys.argv and i:
        lage_schreiben(i, was, ticks)
    if "--zeigen" not in sys.argv and boerse_offen() and i and was != "Setup" and i.get("vor"):
        k = "vor_" + i["vor"]
        if jetzt - st.get(k, 0) > 1800:
            senden("BTC Vorwarnung " + i["vor"],
                   "Vorwarnung %s: %s.\nIn den naechsten ca. 15 Minuten koennte ein Signal kommen. Noch nicht einsteigen, warte auf den Alarm.\nPaper Trading, keine Anlageberatung." % (i["vor"], i["vor_grund"]),
                   "3", "hourglass_flowing_sand")
            st[k] = jetzt; STATUS.write_text(json.dumps(st))
            print("Vorwarnung gesendet:", i["vor"])
    if "--zeigen" in sys.argv or not i or was != "Setup":
        return
    if i["gewinn_pct"] < MIN_GEWINN_PCT:
        print("Gewinn %.1f %% unter %.0f %%, kein Alarm" % (i["gewinn_pct"], MIN_GEWINN_PCT)); return
    if i["rr"] < MIN_RR:
        print("R:R %.1f unter %.1f, kein Alarm" % (i["rr"], MIN_RR)); return
    r = i["richtung"]
    if jetzt - st.get(r, 0) < PAUSE_MIN * 60 and abs(i["preis"] - st.get(r + "_preis", 0)) < i["atr"]:
        return
    text = ("%s: Einstieg %.0f, Stop %.0f, Ziel %.0f (7-Tage-%s)\nR:R %.1f (Risiko %.2f %%, moeglicher Gewinn %.1f %%)\nWarum: %s\n"
            "Paper Trading, keine Anlageberatung.") % (r, i["preis"], i["stop"], i["ziel"], "Hoch" if r == "LONG" else "Tief", i["rr"], i["risiko_pct"], i["gewinn_pct"], warum(i))
    if boerse_offen():
        senden("BTC Signal %s +%.1f %%" % (r, i["gewinn_pct"]), text, "4", "chart_with_upwards_trend" if r == "LONG" else "chart_with_downwards_trend")
    else:
        i["grund"] += " (ausserhalb US-Boerse, ohne Push)"
    st[r] = jetzt; st[r + "_preis"] = i["preis"]; STATUS.write_text(json.dumps(st))
    journal(i)
    try:
        m = papierkonto.eroeffne(i, jetzt)
        if m: print(m)
    except Exception as e:
        print("Papierkonto (eroeffne) Fehler:", e)
    print("Alarm gesendet:", r)


main()
