"""Gesamttest des Labors mit erfundenen Kursen (kein Internet, kein Supabase). Schreibt in einen Temp-Ordner, nicht in den echten Vault.
Aufruf: python bot/test_labor_synthetisch.py [Tage] [Seed] [Tage seit Reset]"""
import json, math, random, re, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
for _n, _a in (('supabase', {'create_client': None}), ('dotenv', {'load_dotenv': lambda *a, **k: None})):   # nur fuer den Test: die echten Pakete werden nicht gebraucht
    if _n not in sys.modules:
        _m = types.ModuleType(_n); _m.__dict__.update(_a); sys.modules[_n] = _m
import lernschleife as L, strategie_labor as SL, kosten as KO, kurse as KU, seite as SE

TAGE = int(sys.argv[1]) if len(sys.argv) > 1 else 9
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 7
RESET_TAGE = float(sys.argv[3]) if len(sys.argv) > 3 else 4.0     # so lange ist der Reset her


def kurse(tage, seed):
    r = random.Random(seed); jetzt = int(time.time()) // 60 * 60
    t0 = jetzt - tage * 86400; p = 50000.0; out = []
    drift = 0.0
    for i in range(tage * 1440):
        if i % 720 == 0:                                  # alle 12 Std neue Marktlage: Trend rauf, runter, seitwaerts
            drift = r.choice([0.00003, -0.00003, 0.0, 0.0])
        rev = -0.02 * (p - 50000.0) / 50000.0 if drift == 0.0 else 0.0
        p *= 1 + drift + rev * 0.01 + r.gauss(0, 0.0007)
        out.append((t0 + i * 60, p))
    return out


def funding(ab, bis, seed):
    r = random.Random(seed); t = (ab // 28800) * 28800
    out = []
    while t <= bis:
        out.append((t, round(r.gauss(0.00008, 0.00006), 6))); t += 28800
    return out


tk = kurse(TAGE, SEED)
tmp = Path(tempfile.mkdtemp(prefix="vault_test_"))
L.VAULT = tmp
KU.lade = lambda tage: tk                             # kein Supabase, kein Zwischenspeicher
SL.RESET_TS = int(tk[-1][0] - RESET_TAGE * 86400)
SL.RESET_ISO = "synthetisch"
KU.funding = lambda ab: funding(tk[0][0], tk[-1][0], SEED)
SL.okx_funding = lambda: {"rate": 0.0001, "next": int(time.time()) + 3600, "ih": 8, "hist": []}
SE.W.lade = lambda jetzt=None: {}                      # keine Nachrichten: Die Seite muss auch ohne Internet fertig werden
t0 = time.time()
SL.main()
dauer = time.time() - t0
print("Dauer main(): %.1f s" % dauer)

ordner = tmp / "Lernen" / "Auswertung"
dateien = sorted(p.name for p in ordner.iterdir())
print("Dateien:", dateien)
for n in ("Zufallsschutz.md", "Kosten-Realismus.md", "Marktphasen-Erkennung.md", "Bot-Konten.md", "Strategie-Dashboard.html"):
    assert (ordner / n).exists(), n
html = (ordner / "Strategie-Dashboard.html").read_text(encoding="utf-8")
m = re.search(r"var D=(\{.*?\});\n</script>", html, re.S)
D = json.loads(m.group(1))
for key in ("bots", "archiv", "welt", "regeln", "kerzen", "k4", "k1"):
    assert D.get(key), "fehlt: " + key
assert len(D["bots"]) >= 19 and all(abs(b["eq"] - 1000) < 900 for b in D["bots"])
print("Dashboard-Daten: %.0f KB, Schluessel: %s" % (len(html) / 1024, sorted(D.keys())))
assert not any(x in html for x in ("__DATEN__", "__SCHRIFT", "/*CSS*/", "/*THREE*/", "/*HAUS*/", "/*APP*/"))
print("ok")
