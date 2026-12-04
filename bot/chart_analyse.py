"""Chart-Analyse für BTC-USDT (nur Paper Trading, keine Anlageberatung).

Holt die Kurse aus der Supabase-Tabelle marktdaten, zeichnet einen dunklen Chart
(Kurs, EMA 20, EMA 60, Unterstützung, Widerstand, EMA-Kreuzungen, Volumen) und
speichert ihn als PNG im Obsidian-Vault unter Analysen/.

Aufruf:
    python bot/chart_analyse.py          # letzte 24 Stunden
    python bot/chart_analyse.py 6h       # letzte 6 Stunden
    python bot/chart_analyse.py 7d       # letzte 7 Tage
    (Einheiten: m = Minuten, h = Stunden, d = Tage, w = Wochen)

Die Zugangsdaten kommen ausschließlich aus .env und werden nie ausgegeben.
"""
import argparse
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["timezone"] = "Europe/Berlin"
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

PROJEKT = Path(__file__).resolve().parent.parent
VAULT = Path.home() / "Projekte" / "obsidian-vault"
ANALYSEN = VAULT / "Analysen"
SYMBOL = "BTC-USDT"
TZ = ZoneInfo("Europe/Berlin")

EINHEITEN = {"m": 1, "h": 60, "d": 1440, "w": 10080}
KERZEN_MINUTEN = [1, 5, 15, 30, 60, 120, 240, 480, 1440]  # mögliche Balkenbreiten
MAX_BALKEN = 400  # so viele Balken sollen es höchstens im Chart sein

FARBEN = {
    "hintergrund": "#0d1117",
    "flaeche": "#161b22",
    "text": "#c9d1d9",
    "raster": "#30363d",
    "kurs": "#58a6ff",
    "ema20": "#f0b429",
    "ema60": "#bc8cff",
    "unterstuetzung": "#3fb950",
    "widerstand": "#f85149",
    "volumen": "#6e7681",
}


def zahl(wert, stellen=1):
    """Deutsche Zahlenschreibweise: 93.123,4"""
    text = f"{wert:,.{stellen}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def parse_zeitraum(text):
    treffer = re.fullmatch(r"(\d+)\s*([mhdw])", text.strip().lower())
    if not treffer or int(treffer[1]) == 0:
        raise SystemExit(f"Zeitraum '{text}' verstehe ich nicht. Beispiele: 90m, 6h, 24h, 7d, 2w")
    return timedelta(minutes=int(treffer[1]) * EINHEITEN[treffer[2]])


def lade_daten(start, ende):
    """Holt die Rohdaten aus Supabase. Gibt nie Zugangsdaten aus."""
    try:
        from dotenv import load_dotenv
        from supabase import create_client
    except ImportError as fehler:
        raise SystemExit(
            f"Python-Paket fehlt ({fehler.name}). Installieren mit: pip install supabase python-dotenv matplotlib pandas"
        )

    load_dotenv(PROJEKT / ".env")
    fehlend = [n for n in ("SUPABASE_URL", "SUPABASE_KEY") if not os.environ.get(n)]
    if fehlend:
        raise SystemExit("In .env fehlt: " + ", ".join(fehlend))

    geheim = os.environ["SUPABASE_KEY"]
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    zeilen, offset = [], 0
    try:
        db = create_client(os.environ["SUPABASE_URL"], geheim)
        while True:
            teil = (
                db.table("marktdaten").select("zeit,preis,volumen").eq("symbol", SYMBOL)
                .gte("zeit", start.strftime(fmt)).lte("zeit", ende.strftime(fmt))
                .order("zeit").range(offset, offset + 999).execute().data
            )
            zeilen += teil
            if len(teil) < 1000:
                break
            offset += 1000
    except Exception as fehler:  # Meldung bereinigen, damit nie ein Schlüssel im Log landet
        meldung = str(fehler).replace(geheim, "***")
        raise SystemExit(f"Abfrage bei Supabase fehlgeschlagen: {type(fehler).__name__}: {meldung}")
    return zeilen


def aufbereiten(zeilen):
    """Ein Wert pro Minute, Zeitzone Berlin."""
    if not zeilen:
        return pd.DataFrame(columns=["preis", "vol24"])
    df = pd.DataFrame(zeilen)
    df["zeit"] = pd.to_datetime(df["zeit"], utc=True).dt.tz_convert(TZ).dt.floor("min")
    df["preis"] = pd.to_numeric(df["preis"], errors="coerce")
    df["vol24"] = pd.to_numeric(df.get("volumen"), errors="coerce")
    df = df.dropna(subset=["preis"]).drop_duplicates("zeit").set_index("zeit").sort_index()
    return df[["preis", "vol24"]]


def baue_balken(df, dauer):
    """Fasst die Minutenwerte zu Balken zusammen (Schlusskurs + Volumen pro Balken)."""
    minuten = dauer.total_seconds() / 60
    schritt = next((s for s in KERZEN_MINUTEN if minuten / s <= MAX_BALKEN), KERZEN_MINUTEN[-1])
    # Gespeichert ist das 24h-Rollvolumen von OKX. Das gehandelte Volumen im Intervall
    # ist daher nur eine Näherung: positiver Zuwachs des 24h-Werts, negative Sprünge = 0.
    zuwachs = df["vol24"].diff().clip(lower=0)
    regel = f"{schritt}min"
    balken = pd.DataFrame({
        "preis": df["preis"].resample(regel).last(),
        "volumen": zuwachs.resample(regel).sum(min_count=1),
    }).dropna(subset=["preis"])
    balken["ema20"] = balken["preis"].ewm(span=20, adjust=False, min_periods=20).mean()
    balken["ema60"] = balken["preis"].ewm(span=60, adjust=False, min_periods=60).mean()
    return balken, schritt


def finde_kreuzungen(balken):
    diff = balken["ema20"] - balken["ema60"]
    davor = diff.shift()
    hoch = balken[(davor <= 0) & (diff > 0)]   # EMA 20 kreuzt von unten nach oben
    runter = balken[(davor >= 0) & (diff < 0)]  # EMA 20 kreuzt von oben nach unten
    return hoch, runter


def finde_extrempunkte(preis):
    """Lokale Hoch- und Tiefpunkte (Kurs ist Maximum/Minimum im Umfeld von +/- k Balken)."""
    k = max(3, len(preis) // 30)
    fenster = 2 * k + 1
    hochs = preis[preis == preis.rolling(fenster, center=True).max()]
    tiefs = preis[preis == preis.rolling(fenster, center=True).min()]
    return hochs, tiefs


def zeichne(balken, schritt, zeitraum_text, hochs, tiefs, kreuz_hoch, kreuz_runter, widerstand, unterstuetzung, pfad):
    plt.rcParams.update({
        "text.color": FARBEN["text"], "axes.labelcolor": FARBEN["text"],
        "xtick.color": FARBEN["text"], "ytick.color": FARBEN["text"],
    })
    fig, (ax, axv) = plt.subplots(
        2, 1, figsize=(14, 8), sharex=True,
        gridspec_kw={"height_ratios": [4, 1], "hspace": 0.05},
    )
    fig.patch.set_facecolor(FARBEN["hintergrund"])
    for a in (ax, axv):
        a.set_facecolor(FARBEN["flaeche"])
        a.grid(True, color=FARBEN["raster"], alpha=0.6, linewidth=0.6)
        for kante in a.spines.values():
            kante.set_color(FARBEN["raster"])

    t = balken.index
    ax.plot(t, balken["preis"], color=FARBEN["kurs"], linewidth=1.4, label="Kurs")
    ax.plot(t, balken["ema20"], color=FARBEN["ema20"], linewidth=1.2, label="EMA 20")
    ax.plot(t, balken["ema60"], color=FARBEN["ema60"], linewidth=1.2, label="EMA 60")

    # Lokale Hoch-/Tiefpunkte dezent, die jeweils letzten als Linien
    ax.scatter(hochs.index, hochs.values, s=14, color=FARBEN["widerstand"], alpha=0.45, zorder=3)
    ax.scatter(tiefs.index, tiefs.values, s=14, color=FARBEN["unterstuetzung"], alpha=0.45, zorder=3)
    for (zeit, wert), farbe, name in (
        (widerstand, FARBEN["widerstand"], "Widerstand"),
        (unterstuetzung, FARBEN["unterstuetzung"], "Unterstützung"),
    ):
        ax.hlines(wert, zeit, t[-1], colors=farbe, linestyles="--", linewidth=1.2, label=name)
        ax.text(1.005, wert, f"{name}\n{zahl(wert)}", color=farbe, fontsize=9, va="center",
                transform=ax.get_yaxis_transform())

    # Kreuzungen: Form + Farbe (Dreieck hoch/grün = EMA 20 steigt über EMA 60)
    ax.scatter(kreuz_hoch.index, kreuz_hoch["ema20"], marker="^", s=90, color=FARBEN["unterstuetzung"],
               edgecolor=FARBEN["hintergrund"], zorder=5, label="EMA-Kreuzung aufwärts")
    ax.scatter(kreuz_runter.index, kreuz_runter["ema20"], marker="v", s=90, color=FARBEN["widerstand"],
               edgecolor=FARBEN["hintergrund"], zorder=5, label="EMA-Kreuzung abwärts")

    # Oben Platz für die Legende lassen, damit sie keine Kurslinie verdeckt
    unten = min(balken["preis"].min(), unterstuetzung[1])
    oben = max(balken["preis"].max(), widerstand[1])
    spanne_y = (oben - unten) or 1.0
    ax.set_ylim(unten - 0.05 * spanne_y, oben + 0.2 * spanne_y)
    ax.set_ylabel("Preis (USDT)")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: zahl(v, 0)))
    legende = ax.legend(loc="upper left", ncol=3, fontsize=9, facecolor=FARBEN["flaeche"], edgecolor=FARBEN["raster"])
    for eintrag in legende.get_texts():
        eintrag.set_color(FARBEN["text"])
    jetzt = datetime.now(TZ)
    ax.set_title(f"{SYMBOL} · letzte {zeitraum_text} · Balken à {schritt} min · Stand {jetzt:%d.%m.%Y %H:%M}",
                 color=FARBEN["text"], fontsize=13, loc="left")

    # Volumen
    if balken["volumen"].notna().any():
        breite = pd.Timedelta(minutes=schritt) * 0.8
        axv.bar(t, balken["volumen"].fillna(0), width=breite, color=FARBEN["volumen"], align="center")
    else:
        axv.text(0.5, 0.5, "Keine Volumendaten vorhanden", transform=axv.transAxes, ha="center", va="center")
    axv.set_ylabel("Volumen (BTC)\nNäherung")

    spanne = t[-1] - t[0]
    axv.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M" if spanne <= pd.Timedelta(days=2) else "%d.%m. %H:%M", tz=TZ))
    axv.xaxis.set_major_locator(mdates.AutoDateLocator(tz=TZ))
    axv.set_xlabel("Zeit (Berliner Zeit)")

    fig.subplots_adjust(left=0.07, right=0.9, top=0.93, bottom=0.1)
    fig.text(0.07, 0.015, "Paper Trading – keine Anlageberatung", color="#8b949e", fontsize=9)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(pfad, dpi=130, facecolor=fig.get_facecolor())
    plt.close(fig)


def analysiere(df, dauer, zeitraum_text, ausgabe):
    """Baut aus den Minutenwerten Balken, Kennzahlen und das PNG. Gibt (Pfad, Kennzahl-Zeilen) zurück."""
    balken, schritt = baue_balken(df, dauer)
    hochs, tiefs = finde_extrempunkte(balken["preis"])
    # Letzte Hoch-/Tiefpunkte; ohne Treffer gelten Höchst-/Tiefstwert des Zeitraums
    widerstand = (hochs.index[-1], float(hochs.iloc[-1])) if len(hochs) else (balken["preis"].idxmax(), float(balken["preis"].max()))
    unterstuetzung = (tiefs.index[-1], float(tiefs.iloc[-1])) if len(tiefs) else (balken["preis"].idxmin(), float(balken["preis"].min()))
    kreuz_hoch, kreuz_runter = finde_kreuzungen(balken)

    pfad = ausgabe / f"Chart_{datetime.now(TZ):%Y-%m-%d_%H-%M}.png"
    zeichne(balken, schritt, zeitraum_text, hochs, tiefs, kreuz_hoch, kreuz_runter, widerstand, unterstuetzung, pfad)

    letzter = float(balken["preis"].iloc[-1])
    erster = float(balken["preis"].iloc[0])
    zeilen = [
        f"Zeitraum: {zeitraum_text} ({balken.index[0]:%d.%m. %H:%M} bis {balken.index[-1]:%d.%m. %H:%M}, Berliner Zeit)",
        f"Messpunkte: {len(df)} Minuten, {len(balken)} Balken à {schritt} min",
        f"Letzter Kurs: {zahl(letzter)} ({(letzter / erster - 1) * 100:+.2f} % im Zeitraum)",
        f"Hoch/Tief: {zahl(float(balken['preis'].max()))} / {zahl(float(balken['preis'].min()))}",
        f"Widerstand (letztes Hoch): {zahl(widerstand[1])} um {widerstand[0]:%d.%m. %H:%M}",
        f"Unterstützung (letztes Tief): {zahl(unterstuetzung[1])} um {unterstuetzung[0]:%d.%m. %H:%M}",
    ]
    ema20, ema60 = balken["ema20"].iloc[-1], balken["ema60"].iloc[-1]
    if pd.notna(ema20) and pd.notna(ema60):
        lage = "über" if ema20 > ema60 else "unter"
        zeilen.append(f"EMA 20 liegt {lage} EMA 60 ({zahl(float(ema20))} / {zahl(float(ema60))})")
    else:
        zeilen.append("EMA 60 noch nicht berechenbar (zu wenige Balken, mindestens 60 nötig)")
    zeilen.append(f"EMA-Kreuzungen: {len(kreuz_hoch)} aufwärts, {len(kreuz_runter)} abwärts")
    luecke = int(df.index.to_series().diff().max().total_seconds() // 60) if len(df) > 1 else 0
    zeilen.append(f"Größte Datenlücke: {luecke} Minuten")
    return pfad, zeilen


def main():
    parser = argparse.ArgumentParser(description="Chart-Analyse BTC-USDT (Paper Trading, keine Anlageberatung)")
    parser.add_argument("zeitraum", nargs="?", default="24h", help="z. B. 90m, 6h, 24h (Standard), 7d, 2w")
    parser.add_argument("--ausgabe", type=Path, default=ANALYSEN, help="Zielordner (Standard: Vault/Analysen)")
    args = parser.parse_args()

    dauer = parse_zeitraum(args.zeitraum)
    ende = datetime.now(timezone.utc)
    df = aufbereiten(lade_daten(ende - dauer, ende))
    if len(df) < 2:
        raise SystemExit(f"Zu wenige Daten für {args.zeitraum} (gefunden: {len(df)}). Läuft okx_sammeln?")

    pfad, zeilen = analysiere(df, dauer, args.zeitraum.lower(), args.ausgabe)
    print("\n".join(zeilen))
    print(f"Chart gespeichert: {pfad}")


if __name__ == "__main__":
    main()
