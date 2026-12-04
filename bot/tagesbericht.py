import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import pstdev
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["timezone"] = "Europe/Berlin"
import matplotlib.pyplot as plt
from dotenv import load_dotenv
from supabase import create_client

PROJEKT = Path(__file__).resolve().parent.parent
VAULT = Path.home() / "Projekte" / "obsidian-vault"
ORDNER = VAULT / "Tagesberichte"
BILDER = ORDNER / "Bilder"
SYMBOL = "BTC-USDT"
TZ = ZoneInfo("Europe/Berlin")

load_dotenv(PROJEKT / ".env")
db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])

# Welcher Tag? Standard: gestern (Berliner Zeit). Sonst: python bot/tagesbericht.py 2026-12-01
tag = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else datetime.now(TZ).date() - timedelta(days=1)
start = datetime(tag.year, tag.month, tag.day, tzinfo=TZ)
ende = start + timedelta(days=1)
fmt = "%Y-%m-%dT%H:%M:%SZ"

zeilen, offset = [], 0
while True:
    teil = (
        db.table("marktdaten").select("zeit,preis").eq("symbol", SYMBOL)
        .gte("zeit", start.astimezone(timezone.utc).strftime(fmt))
        .lt("zeit", ende.astimezone(timezone.utc).strftime(fmt))
        .order("zeit").range(offset, offset + 999).execute().data
    )
    zeilen += teil
    if len(teil) < 1000:
        break
    offset += 1000

# Ein Preis pro Minute (doppelte Einträge zählen nur einmal)
punkte = {}
for z in zeilen:
    t = datetime.fromisoformat(z["zeit"]).astimezone(TZ).replace(second=0, microsecond=0)
    punkte.setdefault(t, float(z["preis"]))
zeiten = sorted(punkte)
preise = [punkte[t] for t in zeiten]

ORDNER.mkdir(parents=True, exist_ok=True)
BILDER.mkdir(parents=True, exist_ok=True)
datei = ORDNER / f"{tag}.md"
vortag = tag - timedelta(days=1)
kopf = (
    f"---\ntags: [tagesbericht, btc]\ndatum: {tag}\n---\n"
    f"# Tagesbericht {SYMBOL} {tag}\n\n"
    f"Teil von [[Trading-Bot]] · [[Daten]] · Vortag: [[Tagesberichte/{vortag}|{vortag}]]\n\n"
)

if len(preise) < 2:
    datei.write_text(kopf + "Für diesen Tag liegen keine oder zu wenige Kursdaten vor.\n", encoding="utf-8")
    print("Keine Daten, Notiz geschrieben:", datei)
    raise SystemExit

i_hoch = preise.index(max(preise))
i_tief = preise.index(min(preise))
renditen = [preise[i] / preise[i - 1] - 1 for i in range(1, len(preise))]
luecke = max(int((zeiten[i] - zeiten[i - 1]).total_seconds() // 60) for i in range(1, len(zeiten)))

def pct(a, b):
    return (b / a - 1) * 100

tabelle = [
    ("Eröffnung (erster Kurs)", f"{preise[0]:.1f} um {zeiten[0]:%H:%M}"),
    ("Schluss (letzter Kurs)", f"{preise[-1]:.1f} um {zeiten[-1]:%H:%M}"),
    ("Veränderung", f"{pct(preise[0], preise[-1]):+.2f} %"),
    ("Hoch", f"{preise[i_hoch]:.1f} um {zeiten[i_hoch]:%H:%M}"),
    ("Tief", f"{preise[i_tief]:.1f} um {zeiten[i_tief]:%H:%M}"),
    ("Spanne Tief bis Hoch", f"{pct(preise[i_tief], preise[i_hoch]):.2f} %"),
    ("Schwankung pro Minute", f"{pstdev(renditen) * 100:.3f} %"),
    ("Messpunkte", f"{len(preise)} von 1440 Minuten ({len(preise) / 1440 * 100:.0f} %)"),
    ("Größte Lücke", f"{luecke} Minuten"),
]

stunden = {}
for t, p in zip(zeiten, preise):
    stunden.setdefault(t.hour, []).append(p)

text = kopf + "| Kennzahl | Wert |\n| --- | --- |\n"
text += "".join(f"| {k} | {v} |\n" for k, v in tabelle)
text += f"\n![[Tagesberichte/Bilder/{tag}.png]]\n\n## Verlauf nach Stunden (Berliner Zeit)\n\n"
text += "| Stunde | Erster | Letzter | Hoch | Tief | Veränderung |\n| --- | --- | --- | --- | --- | --- |\n"
for h in sorted(stunden):
    s = stunden[h]
    text += f"| {h:02d}:00 | {s[0]:.1f} | {s[-1]:.1f} | {max(s):.1f} | {min(s):.1f} | {pct(s[0], s[-1]):+.2f} % |\n"
text += "\n## Eigene Notizen\n\n"

plt.figure(figsize=(10, 4))
plt.plot(zeiten, preise, linewidth=1)
plt.title(f"{SYMBOL} am {tag} (Berliner Zeit)")
plt.ylabel("Preis (USDT)")
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(BILDER / f"{tag}.png", dpi=120)

datei.write_text(text, encoding="utf-8")
print("Notiz geschrieben:", datei)

# Automatisch zu GitHub hochladen, damit Max den Bericht bekommt
import subprocess
umgebung = dict(os.environ, PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")

def git(*befehl):
    return subprocess.run(["git", "-C", str(VAULT), *befehl], env=umgebung, capture_output=True, text=True)

git("add", "Tagesberichte")
if git("diff", "--cached", "--quiet").returncode != 0:
    git("commit", "-m", f"Tagesbericht {tag}")
ergebnis = git("pull", "--rebase", "--autostash")
if ergebnis.returncode != 0:
    print("Fehler bei git pull:", ergebnis.stderr)
ergebnis = git("push")
print("Hochgeladen." if ergebnis.returncode == 0 else f"Fehler bei git push: {ergebnis.stderr}")
