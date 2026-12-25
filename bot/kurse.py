"""Kurse aus Supabase und Funding von OKX, beides mit Zwischenspeicher (~/.cache/necrobull/).

Kurse: Es wird nur geladen, was seit dem letzten Lauf neu ist. Ohne Zwischenspeicher wuerde jeder Lauf
alle Minutenkurse seit dem Reset neu holen, und das werden jeden Tag mehr.
Funding: OKX gibt nur die letzten drei Monate heraus. Darum merken wir uns alles, was wir schon einmal gesehen haben."""
import gzip, json, time
from pathlib import Path
import lernschleife as L, kosten as KO

ORDNER = Path.home() / ".cache" / "necrobull"
VOLL_NACH = 86400          # einmal am Tag alles frisch laden (falls Kurse nachgetragen wurden)


def _lies(name):
    try: return json.loads(gzip.decompress((ORDNER / name).read_bytes()).decode("utf-8"))
    except Exception: return None


def _schreib(name, daten):
    try:
        ORDNER.mkdir(parents=True, exist_ok=True)
        (ORDNER / name).write_bytes(gzip.compress(json.dumps(daten, separators=(",", ":")).encode("utf-8"), 6))
    except Exception as e: print("Zwischenspeicher %s nicht geschrieben: %s" % (name, e))


def lade(tage):
    """Sortierte Liste (Zeitpunkt in Sekunden, Preis), ein Kurs pro Minute."""
    jetzt = time.time(); ab = jetzt - tage * 86400; c = _lies("ticks.json.gz") or {}; d = {int(t): float(p) for t, p in c.get("t", [])}
    if d and c.get("von", jetzt) <= ab + 60 and jetzt - c.get("voll", 0) < VOLL_NACH:
        voll, von = c["voll"], c["von"]
        for t, p in L.lade_ticks((jetzt - max(d)) / 86400.0 + 0.02): d.setdefault(int(t), float(p))       # etwa 30 Minuten Ueberlappung
    else:
        voll, von, d = jetzt, ab, {int(t): float(p) for t, p in L.lade_ticks(tage)}
    ticks = sorted(d.items())
    _schreib("ticks.json.gz", {"voll": voll, "von": von, "t": ticks})
    return [x for x in ticks if x[0] >= ab]


def funding(ab):
    """Funding-Raten ab dem Zeitpunkt als sortierte Liste (Zeitpunkt, Rate) oder None."""
    d = {int(t): float(r) for t, r in (_lies("funding.json.gz") or [])}
    neu = KO.lade_funding(ab, seiten=2 + int((time.time() - ab) / (100 * 28800)))
    for t, r in neu or []: d[int(t)] = float(r)
    if neu: _schreib("funding.json.gz", sorted(d.items()))
    return [x for x in sorted(d.items()) if x[0] >= ab] or None
