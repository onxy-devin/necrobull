"""Lernschleife: wertet jede Nacht aus, was die Signale des Wächters wirklich gebracht haetten,
und schreibt das nach Obsidian (Lernen/Auswertung/). Nur Paper Trading, keine Anlageberatung.
Aufruf: python bot/lernschleife.py"""
import bisect, os, re, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

PROJ = Path(__file__).resolve().parent.parent
VAULT = Path(os.path.expanduser("~/Projekte/obsidian-vault"))
TZ = ZoneInfo("Europe/Berlin")
FEE_PCT = 0.10          # ANNAHME: Gebuehren hin und zurueck in Prozent (bitte mit den echten OKX-Gebuehren abgleichen)
SCHWELLEN = [1.0, 2.0, 3.0, 4.0]   # Mindestgewinn in Prozent, die verglichen werden
MIN_RR = 2.0


def lade_wachter():
    """Die Rechenregeln des Waechters (bot/signal_alarm.py) ohne ihn zu starten."""
    q = (PROJ / "bot" / "signal_alarm.py").read_text(encoding="utf-8").rstrip()
    if q.endswith("main()"):
        q = q[:-len("main()")]
    ns = {"__file__": str(PROJ / "bot" / "signal_alarm.py")}
    exec(compile(q, "signal_alarm.py", "exec"), ns)
    return ns


def lade_ticks(tage=7):
    from dotenv import load_dotenv
    from supabase import create_client
    load_dotenv(PROJ / ".env")
    db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    ab = (datetime.now(timezone.utc) - timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
    zeilen, off = [], 0
    while True:
        teil = (db.table("marktdaten").select("zeit,preis").eq("symbol", "BTC-USDT")
                .gte("zeit", ab).order("zeit").range(off, off + 999).execute().data)
        zeilen += teil
        if len(teil) < 1000:
            break
        off += 1000
    t = {}
    for z in zeilen:
        t.setdefault(int(datetime.fromisoformat(z["zeit"]).timestamp()) // 60 * 60, float(z["preis"]))
    return sorted(t.items())


def ausgang(ticks, zeiten, t0, richtung, stop, ziel):
    """Welcher Kurs wird zuerst erreicht: Stop oder Ziel? -> (Ergebnis, Minuten, bester, schlechtester Weg in %)."""
    k = bisect.bisect_left(zeiten, t0)
    if k >= len(ticks):
        return "offen", 0, 0.0, 0.0
    start = ticks[k][1]; best = schlecht = 0.0
    for t, p in ticks[k:]:
        pct = 100 * (p - start) / start * (1 if richtung == "LONG" else -1)
        best, schlecht = max(best, pct), min(schlecht, pct)
        if (richtung == "LONG" and p <= stop) or (richtung == "SHORT" and p >= stop):
            return "Stop", int((t - t0) / 60), best, schlecht
        if (richtung == "LONG" and p >= ziel) or (richtung == "SHORT" and p <= ziel):
            return "Ziel", int((t - t0) / 60), best, schlecht
    return "offen", int((ticks[-1][0] - t0) / 60), best, schlecht


def journal_lesen():
    f = VAULT / "Signale" / "Signal-Journal.md"
    if not f.exists():
        return []
    out = []
    for zeile in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|\s*(\d{4}-\d\d-\d\d \d\d:\d\d)\s*\|\s*(LONG|SHORT)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|(.*)\|", zeile)
        if m:
            t0 = int(datetime.strptime(m.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp())
            out.append(dict(zeit=m.group(1), t0=t0, richtung=m.group(2), einstieg=float(m.group(3)),
                            stop=float(m.group(4)), ziel=float(m.group(5)), rr=float(m.group(6)), grund=m.group(7).strip()))
    return out


def gross(ticks_bis_jetzt):
    st = {}
    for t, p in ticks_bis_jetzt:
        st[t // 3600] = p
    return {"hoch": max(p for _, p in ticks_bis_jetzt), "tief": min(p for _, p in ticks_bis_jetzt),
            "c": [st[k] for k in sorted(st)][:-1]}


def backtest(ns, ticks, mindest, vorlauf_h=18, schritt_min=15):
    """Spielt die Regeln des Waechters ueber die vorhandenen Kurse ab (ohne in die Zukunft zu schauen)."""
    ns["MIN_GEWINN_PCT"] = mindest
    zeiten = [t for t, _ in ticks]
    trades, frei = [], 0
    t = zeiten[0] + vorlauf_h * 3600
    while t <= zeiten[-1] - 600:
        if t >= frei:
            j = bisect.bisect_right(zeiten, t)
            fenster = ticks[max(0, bisect.bisect_left(zeiten, t - 72 * 3600)):j]
            try:
                i, was = ns["analyse"](fenster, gross(ticks[:j]))
            except Exception:
                i = None
            if i and was == "Setup" and i["rr"] >= MIN_RR and i["gewinn_pct"] >= mindest:
                erg, minuten, best, schlecht = ausgang(ticks, zeiten, t, i["richtung"], i["stop"], i["ziel"])
                trades.append(dict(t=t, richtung=i["richtung"], rr=i["rr"], risiko_pct=i["risiko_pct"],
                                   gewinn_pct=i["gewinn_pct"], ergebnis=erg, minuten=minuten))
                frei = t + max(minuten, 15) * 60
        t += schritt_min * 60
    return trades


def statistik(trades):
    zu = [x for x in trades if x["ergebnis"] != "offen"]
    n, w = len(zu), sum(1 for x in zu if x["ergebnis"] == "Ziel")
    if not zu:
        return dict(alle=len(trades), n=0, ziel=0, stop=0, offen=len(trades), quote=None, erwartung=None, dauer=None)
    r = [((x["rr"] if x["ergebnis"] == "Ziel" else -1.0) - FEE_PCT / x["risiko_pct"]) for x in zu]
    return dict(alle=len(trades), n=n, ziel=w, stop=n - w, offen=len(trades) - n,
                quote=100.0 * w / n, erwartung=sum(r) / n, dauer=sum(x["minuten"] for x in zu) / n)


def f(v, fmt="%.1f", leer="-"):
    return leer if v is None else fmt % v


def schreiben(ticks, journal, jerg, tabelle, tage):
    ordner = VAULT / "Lernen" / "Auswertung"; ordner.mkdir(parents=True, exist_ok=True)
    heute = datetime.now(TZ).strftime("%Y-%m-%d")
    z = ["---", "tags: [lernen, auswertung, signale]", "datum: %s" % heute, "---",
         "# Auswertung %s" % heute, "",
         "Teil von [[Lehrplan Trading]] - [[Signal-Journal]] - [[Chatanalyse]]",
         "Paper Trading, keine Anlageberatung.", "",
         "Datenbasis: **%.1f Tage** Kurse (jede Minute, aus Supabase), Stand %s." % (tage, datetime.now(TZ).strftime("%d.%m.%Y %H:%M")), ""]
    z += ["## 1. Was die echten Signale des Waechters gebracht haetten", ""]
    if not journal:
        z += ["Noch keine Signale im Journal.", ""]
    else:
        z += ["| Zeit | Richtung | Einstieg | Stop | Ziel | R:R | Ergebnis | Dauer |", "|---|---|---|---|---|---|---|---|"]
        for j, (erg, minu, best, schlecht) in zip(journal, jerg):
            z.append("| %s | %s | %.0f | %.0f | %.0f | %.1f | %s | %s |" % (j["zeit"], j["richtung"], j["einstieg"], j["stop"], j["ziel"], j["rr"], erg, "%d Min" % minu if minu else "-"))
        z.append("")
    z += ["## 2. Rueckblick: dieselben Regeln ueber alle vorhandenen Kurse (Backtest)", "",
          "Die Regeln des Waechters werden Schritt fuer Schritt abgespielt, ohne in die Zukunft zu schauen. "
          "Annahme Gebuehren: %.2f %% pro Trade (hin und zurueck). R:R ab %.1f." % (FEE_PCT, MIN_RR), "",
          "| Mindestgewinn | Trades | Ziel | Stop | offen | Trefferquote | Ø Ergebnis in R (nach Gebuehren) | Ø Dauer |", "|---|---|---|---|---|---|---|---|"]
    for mind, s in tabelle:
        z.append("| %.0f %% | %d | %d | %d | %d | %s | %s | %s |" % (mind, s["alle"], s["ziel"], s["stop"], s["offen"],
                 f(s["quote"], "%.0f %%"), f(s["erwartung"], "%+.2f"), f(s["dauer"], "%.0f Min")))
    z += ["", "R bedeutet: ein Verlust ist -1, ein Gewinn ist +R:R. Ein Wert ueber 0 heisst: im Schnitt gewinnbringend.", ""]
    z += ["## 3. Was daraus folgt (automatisch, nur Fakten)", ""]
    maxn = max((s["n"] for _, s in tabelle), default=0)
    if maxn < 30:
        z.append("- **Zu wenig Daten:** Hoechstens %d abgeschlossene Trades. Unter 30 Trades sagt eine Trefferquote nichts Verlaessliches. Weiter sammeln, keine Regel aendern." % maxn)
    else:
        z.append("- Mit %d abgeschlossenen Trades ist die Aussage etwas belastbarer, aber immer noch nicht sicher." % maxn)
    for mind, s in tabelle:
        if s["n"] >= 10 and s["erwartung"] is not None:
            z.append("- Mindestgewinn %.0f %%: Ø %+.2f R pro Trade (%d Trades)." % (mind, s["erwartung"], s["n"]))
    if not any(s["alle"] for _, s in tabelle):
        z.append("- Im Zeitraum hat keine Einstellung ein Signal ausgeloest.")
    z += ["- Der Zeitraum ist kurz und enthaelt vielleicht nur eine Marktphase. Gute Zahlen hier sind kein Beweis fuer die Zukunft (Overfitting).", "",
          "## 4. Naechste Schritte", "",
          "- [ ] Weiter sammeln, bis mindestens 30 Trades pro Einstellung da sind",
          "- [ ] Gebuehren mit den echten OKX-Gebuehren pruefen (Annahme oben)",
          "- [ ] Erst dann Regeln anpassen, immer an neuen, ungesehenen Daten gegenpruefen (Walk-Forward)", ""]
    (ordner / ("Auswertung %s.md" % heute)).write_text("\n".join(z), encoding="utf-8")
    idx = ordner / "Auswertung Uebersicht.md"
    kopf = "---\ntags: [lernen, auswertung]\n---\n# Auswertung Uebersicht\n\nTeil von [[Lehrplan Trading]]. Jede Nacht kommt eine neue Notiz dazu.\n\n"
    alt = idx.read_text(encoding="utf-8") if idx.exists() else kopf
    zeile = "- [[Auswertung %s]]" % heute
    if zeile not in alt:
        idx.write_text(alt.rstrip("\n") + "\n" + zeile + "\n", encoding="utf-8")


def main():
    ns = lade_wachter()
    ticks = lade_ticks()
    if len(ticks) < 24 * 60:
        print("Zu wenig Kurse fuer eine Auswertung (%d)." % len(ticks)); return
    zeiten = [t for t, _ in ticks]
    journal = journal_lesen()
    jerg = [ausgang(ticks, zeiten, j["t0"], j["richtung"], j["stop"], j["ziel"]) for j in journal]
    tabelle = [(m, statistik(backtest(ns, ticks, m))) for m in SCHWELLEN]
    schreiben(ticks, journal, jerg, tabelle, (zeiten[-1] - zeiten[0]) / 86400.0)
    print("Auswertung geschrieben, %d Kurse, %d Journal-Signale." % (len(ticks), len(journal)))


if __name__ == "__main__":
    main()

