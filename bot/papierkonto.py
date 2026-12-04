"""Papierkonto: fuehrt die Signale des Signal-Waechters als Papier-Trades (kein echtes Geld).
- eroeffne(info): oeffnet bei einem Signal eine Papier-Position (eine gleichzeitig), mit Stop und Ziel.
- pruefe(ticks):  prueft die offene Position gegen die neuen Kurse und schliesst sie bei Stop oder Ziel.
Zustand: papierkonto.json im Projekt. Trades und Stand: Obsidian Signale/Papier-Trades.md und Signale/Papierkonto.md.
Annahmen (anpassbar, nur Beispielwerte): Startkapital, 1 % Risiko pro Trade, 0,1 % Gebuehr je Seite, kein Hebel.
Nur Paper Trading. Keine Anlageberatung."""
import json, os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PROJ = Path(__file__).resolve().parent.parent
STATE = PROJ / "papierkonto.json"
VAULT = Path(os.path.expanduser("~/Projekte/obsidian-vault")) / "Signale"
TZ = ZoneInfo("Europe/Berlin")

START_KAPITAL = 10000.0     # USDT, Beispielwert
RISIKO_PCT = 1.0            # pro Trade (Anteil des Kontos, der bis zum Stop verloren gehen darf)
GEBUEHR_PCT = 0.10          # je Seite (Beispielwert, echte Gebuehren bei OKX nachlesen)
TAGESVERLUST_PCT = 2.0      # danach keine neue Position mehr an diesem Tag
MAX_TRADES_TAG = 5          # hoechstens so viele neue Positionen pro Tag


def _tag(ts=None):
    return datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d") if ts else datetime.now(TZ).strftime("%Y-%m-%d")


def laden():
    try:
        s = json.loads(STATE.read_text())
    except Exception:
        s = {}
    s.setdefault("kontostand", START_KAPITAL)
    s.setdefault("position", None)
    s.setdefault("trades", 0)
    s.setdefault("tag", "")
    s.setdefault("tag_start", s["kontostand"])
    s.setdefault("tag_trades", 0)
    return s


def speichern(s):
    STATE.write_text(json.dumps(s, indent=1))


def _neuer_tag(s, tag):
    if s["tag"] != tag:
        s["tag"], s["tag_start"], s["tag_trades"] = tag, s["kontostand"], 0


def groesse(kontostand, preis, stop):
    """Menge in BTC: Risikobetrag / Stop-Abstand, hoechstens so viel, wie das Konto ohne Hebel hergibt."""
    abstand = abs(preis - stop)
    if abstand <= 0:
        return 0.0
    menge = (kontostand * RISIKO_PCT / 100.0) / abstand
    return min(menge, kontostand / preis / (1 + GEBUEHR_PCT / 100.0))


def ergebnis(richtung, einstieg, ausstieg, menge):
    brutto = (ausstieg - einstieg) * menge if richtung == "LONG" else (einstieg - ausstieg) * menge
    gebuehr = (einstieg + ausstieg) * menge * GEBUEHR_PCT / 100.0
    return brutto - gebuehr, brutto, gebuehr


def eroeffne(i, jetzt):
    """Oeffnet eine Papier-Position aus einem Signal (Dict aus signal_alarm.analyse). Gibt Text oder None zurueck."""
    s = laden(); _neuer_tag(s, _tag(jetzt))
    if s["position"]:
        return None
    if s["tag_trades"] >= MAX_TRADES_TAG:
        return "Kein Papier-Trade: Tageslimit an Trades erreicht"
    if s["kontostand"] - s["tag_start"] <= -s["tag_start"] * TAGESVERLUST_PCT / 100.0:
        return "Kein Papier-Trade: Tagesverlust-Limit erreicht"
    r, preis, stop, ziel = i["richtung"], i["preis"], i["stop"], i["ziel"]
    if (r == "LONG" and not stop < preis < ziel) or (r == "SHORT" and not ziel < preis < stop):
        return "Kein Papier-Trade: Stop und Ziel passen nicht zur Richtung"
    menge = groesse(s["kontostand"], preis, stop)
    if menge <= 0:
        return None
    s["position"] = {"richtung": r, "einstieg": preis, "stop": stop, "ziel": ziel, "menge": menge,
                     "zeit": jetzt, "rr": i.get("rr"), "grund": i.get("grund", "")}
    s["tag_trades"] += 1
    speichern(s); stand_schreiben(s)
    return "Papier-Trade eroeffnet: %s %.5f BTC bei %.1f" % (r, menge, preis)


def pruefe(ticks):
    """Prueft die offene Position gegen alle Kurse seit der Eroeffnung. Gibt Text bei Schliessung zurueck."""
    s = laden(); p = s["position"]
    if not p:
        return None
    for t, kurs in ticks:
        if t <= p["zeit"]:
            continue
        r = p["richtung"]
        if r == "LONG":
            hit_stop, hit_ziel = kurs <= p["stop"], kurs >= p["ziel"]
        else:
            hit_stop, hit_ziel = kurs >= p["stop"], kurs <= p["ziel"]
        if hit_stop or hit_ziel:
            ausstieg = kurs if hit_stop else p["ziel"]    # Stop: echter Kurs (auch schlechter), Ziel: Zielpreis
            netto, brutto, gebuehr = ergebnis(r, p["einstieg"], ausstieg, p["menge"])
            s["kontostand"] += netto; s["trades"] += 1; s["position"] = None
            _neuer_tag(s, _tag(t))
            trade_loggen(p, ausstieg, t, "Stop" if hit_stop else "Ziel", netto, gebuehr, s["kontostand"])
            speichern(s); stand_schreiben(s)
            return "Papier-Trade geschlossen (%s): %+.2f USDT netto" % ("Stop" if hit_stop else "Ziel", netto)
    return None


def trade_loggen(p, ausstieg, t, grund, netto, gebuehr, konto):
    VAULT.mkdir(parents=True, exist_ok=True)
    f = VAULT / "Papier-Trades.md"
    if not f.exists():
        f.write_text("---\ntags: [signale, btc, papier]\n---\n# Papier-Trades\n\nTeil von [[Trading-Bot]] - [[Papierkonto]]. Paper Trading, keine Anlageberatung.\n\n"
                     "| Eroeffnet | Geschlossen | Richtung | Menge BTC | Einstieg | Stop | Ziel | Ausstieg | Grund | Gebuehren | Netto USDT | Konto |\n"
                     "|---|---|---|---|---|---|---|---|---|---|---|---|\n", encoding="utf-8")
    z = lambda ts: datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d %H:%M")
    with f.open("a", encoding="utf-8") as fh:
        fh.write("| %s | %s | %s | %.5f | %.1f | %.1f | %.1f | %.1f | %s | %.2f | %+.2f | %.2f |\n" % (
            z(p["zeit"]), z(t), p["richtung"], p["menge"], p["einstieg"], p["stop"], p["ziel"], ausstieg, grund, gebuehr, netto, konto))


def stand_schreiben(s):
    VAULT.mkdir(parents=True, exist_ok=True)
    z = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    zeilen = ["---", "tags: [signale, btc, papier]", "---", "# Papierkonto", "",
              "Teil von [[Trading-Bot]] - [[Papier-Trades]]. Paper Trading, keine Anlageberatung.", "",
              "Stand: **%s** (Berlin). Startkapital %.0f USDT, Risiko %.1f %% pro Trade, Gebuehr %.2f %% je Seite (Beispielwerte), kein Hebel." % (z, START_KAPITAL, RISIKO_PCT, GEBUEHR_PCT), "",
              "| | |", "|---|---|",
              "| Kontostand | %.2f USDT |" % s["kontostand"],
              "| Ergebnis seit Start | %+.2f USDT (%+.2f %%) |" % (s["kontostand"] - START_KAPITAL, 100 * (s["kontostand"] / START_KAPITAL - 1)),
              "| Geschlossene Trades | %d |" % s["trades"],
              "| Trades heute | %d von %d |" % (s["tag_trades"], MAX_TRADES_TAG), ""]
    p = s["position"]
    if p:
        zeilen += ["## Offene Position", "",
                   "- %s %.5f BTC, Einstieg %.1f, Stop %.1f, Ziel %.1f" % (p["richtung"], p["menge"], p["einstieg"], p["stop"], p["ziel"]), ""]
    else:
        zeilen += ["## Keine offene Position", ""]
    (VAULT / "Papierkonto.md").write_text("\n".join(zeilen), encoding="utf-8")
