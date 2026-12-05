"""Konten fuer das Strategie-Labor: jeder Bot hat sein eigenes Papier-Konto mit 1.000 USDT (nur Paper Trading, keine Anlageberatung).

Wie bei einem echten Trading-Bot:
- Positionsgroesse aus dem Risiko: Der Verlust bei Stop-Ausloesung soll hoechstens RISIKO_PCT des aktuellen Guthabens betragen.
- Maximaler Einsatz: Der Positionswert darf hoechstens MAX_EINSATZ_PCT des aktuellen Guthabens sein (kein Hebel).
- Gebuehr bei Ein- und Ausstieg (je Seite), Ausstieg zum echten Kurs (kann schlechter als der Stop sein).
- Nur eine Position gleichzeitig je Bot, Tagesverlust-Limit, maximale Trades pro Tag, Zeitausstieg.
- Gewinne und Verluste werden in USDT berechnet, das Guthaben waechst oder schrumpft (Zinseszins).
Alles wird bei jedem Lauf aus den Kursen ab dem Reset-Zeitpunkt neu berechnet (deterministisch, kein gespeicherter Zustand)."""
import bisect
from datetime import datetime
from zoneinfo import ZoneInfo

START_KAPITAL = 1000.0     # USDT je Bot
RISIKO_PCT = 2.5           # max. Verlust pro Trade in % des aktuellen Guthabens (bei Stop); Devin: 2 bis 3 %, Mitte = 2,5
MAX_EINSATZ_PCT = 50.0     # max. Positionswert in % des aktuellen Guthabens (kein Hebel)
GEBUEHR_SEITE_PCT = 0.05   # je Seite in % des Positionswerts = OKX-Standard-Taker fuer BTC-USDT-Perpetual (Spot-Taker waere 0,10 %)
SLIPPAGE_SEITE_PCT = 0.02  # ANNAHME: Marktkurs-Abweichung je Seite zu unseren Ungunsten (Einstieg und Ausstieg)
TAGESVERLUST_PCT = 3.0     # ab diesem Tagesverlust (in % vom Tagesstart-Guthaben) keine neuen Trades mehr an dem Tag
MAX_TRADES_TAG = 10        # hoechstens so viele neue Trades pro Tag
MAX_STUNDEN = 24           # Zeitausstieg: nach so vielen Stunden wird zum Marktkurs geschlossen
MIN_POSITION = 10.0        # kleinere Positionen (USDT) werden nicht eroeffnet
TZ = ZoneInfo("Europe/Berlin")
GRUENDE = ["Stop", "Ziel", "Zeit"]


def ausstieg(ticks, zeiten, t0, richtung, stop, ziel):
    """Einstieg zum ersten Kurs ab t0, dann Stop/Ziel/Zeit. -> (einstieg, grund, t_aus, preis_aus, letzter_kurs)."""
    k = bisect.bisect_left(zeiten, t0)
    if k >= len(ticks):
        return None
    ein = ticks[k][1]; ende = ticks[k][0] + MAX_STUNDEN * 3600
    for t, p in ticks[k + 1:]:
        if (richtung == "LONG" and p <= stop) or (richtung == "SHORT" and p >= stop):
            return ein, "Stop", t, p, p
        if (richtung == "LONG" and p >= ziel) or (richtung == "SHORT" and p <= ziel):
            return ein, "Ziel", t, p, p
        if t >= ende:
            return ein, "Zeit", t, p, p
    return ein, "offen", ticks[-1][0], None, ticks[-1][1]


def trade_aus_regel(x, ticks, zeiten):
    """Bringt Trades aus Labor (entry/stop/ziel) oder Waechter-Backtest (nur Prozentwerte) in dieselbe Form."""
    if x.get("stop") is not None and x.get("ziel") is not None:
        return dict(t=x["t"], richtung=x["richtung"], stop=x["stop"], ziel=x["ziel"])
    j = min(bisect.bisect_left(zeiten, x["t"]), len(ticks) - 1); e = ticks[j][1]
    s = 1 if x["richtung"] == "LONG" else -1
    return dict(t=x["t"], richtung=x["richtung"], stop=e * (1 - s * x["risiko_pct"] / 100.0), ziel=e * (1 + s * x["gewinn_pct"] / 100.0))


def simuliere(trades, ticks, zeiten, reset_ts, start=None):
    """Spielt die Trades einer Regel auf einem Konto durch. Nur Trades ab reset_ts."""
    start = START_KAPITAL if start is None else start
    eq, spitze, dd_max = start, start, 0.0
    tag, tag_start, tag_n = None, start, 0
    rows, kurve, gebuehren = [], [[int(reset_ts), round(start, 2)]], 0.0
    uebersprungen = {"Tageslimit": 0, "Max Trades": 0, "Zu klein": 0, "Stop schon erreicht": 0}
    offen = None; summe_g = summe_v = 0.0; n_g = n_v = 0; groesster_v = 0.0; beste = 0.0
    for raw in sorted(trades, key=lambda x: x["t"]):
        if raw["t"] < reset_ts:
            continue
        x = trade_aus_regel(raw, ticks, zeiten)
        d = datetime.fromtimestamp(x["t"], TZ).date()
        if d != tag:
            tag, tag_start, tag_n = d, eq, 0
        if eq <= tag_start * (1 - TAGESVERLUST_PCT / 100.0):
            uebersprungen["Tageslimit"] += 1; continue
        if tag_n >= MAX_TRADES_TAG:
            uebersprungen["Max Trades"] += 1; continue
        a = ausstieg(ticks, zeiten, x["t"], x["richtung"], x["stop"], x["ziel"])
        if a is None:
            continue
        ein, grund, t_aus, p_aus, letzter = a
        lang = 1 if x["richtung"] == "LONG" else -1
        dist = (ein - x["stop"]) * lang
        if dist <= 0:
            uebersprungen["Stop schon erreicht"] += 1; continue
        pos = min(eq * RISIKO_PCT / 100.0 / (dist / ein), eq * MAX_EINSATZ_PCT / 100.0)
        if pos < MIN_POSITION:
            uebersprungen["Zu klein"] += 1; continue
        menge = pos / ein
        tag_n += 1
        if grund == "offen":
            roh = menge * (letzter * (1 - lang * SLIPPAGE_SEITE_PCT / 100.0) - ein * (1 + lang * SLIPPAGE_SEITE_PCT / 100.0)) * lang
            offen = dict(t=int(x["t"]), richtung=x["richtung"], einstieg=round(ein, 1), stop=round(x["stop"], 1), ziel=round(x["ziel"], 1),
                         kurs=round(letzter, 1), position=round(pos, 2), pnl=round(roh - pos * GEBUEHR_SEITE_PCT / 100.0, 2))
            break
        gebuehr = pos * GEBUEHR_SEITE_PCT / 100.0 + menge * p_aus * GEBUEHR_SEITE_PCT / 100.0
        slip = SLIPPAGE_SEITE_PCT / 100.0
        netto = menge * (p_aus * (1 - lang * slip) - ein * (1 + lang * slip)) * lang - gebuehr
        gebuehren += gebuehr
        vorher = eq; eq += netto
        spitze = max(spitze, eq); dd_max = max(dd_max, (spitze - eq) / spitze * 100.0)
        if netto > 0:
            summe_g += netto; n_g += 1; beste = max(beste, netto)
        else:
            summe_v += -netto; n_v += 1; groesster_v = max(groesster_v, -netto)
        rows.append([int(x["t"]), lang, round(ein, 1), round(p_aus, 1), int(t_aus), round(pos, 2), round(netto, 2), round(gebuehr, 2),
                     GRUENDE.index(grund), round(eq, 2), round(100.0 * netto / vorher, 2)])
        kurve.append([int(t_aus), round(eq, 2)])
    gesamt = eq + (offen["pnl"] if offen else 0.0)
    n = n_g + n_v
    return dict(guthaben=round(gesamt, 2), realisiert=round(eq, 2), pnl=round(gesamt - start, 2), pct=round(100.0 * (gesamt - start) / start, 2),
                n=n, gewonnen=n_g, verloren=n_v, treffer=None if not n else round(100.0 * n_g / n, 1),
                pf=None if summe_v == 0 else round(summe_g / summe_v, 2), pf_unendlich=bool(summe_v == 0 and summe_g > 0),
                schnitt_g=None if not n_g else round(summe_g / n_g, 2), schnitt_v=None if not n_v else round(-summe_v / n_v, 2),
                groesster_verlust=round(-groesster_v, 2), bester=round(beste, 2), dd=round(dd_max, 2), gebuehren=round(gebuehren, 2),
                offen=offen, uebersprungen=uebersprungen, trades=rows, kurve=kurve)


def kurve_klein(kurve, maxn=60):
    if len(kurve) <= maxn:
        return kurve
    schritt = (len(kurve) - 1) / float(maxn - 1)
    return [kurve[int(round(i * schritt))] for i in range(maxn)]
