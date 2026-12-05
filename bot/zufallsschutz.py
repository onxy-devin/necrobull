"""Zufallsschutz fuer das Strategie-Labor (nur Paper Trading, keine Anlageberatung).

Problem: Wer viele Regeln testet, findet immer eine, die nur durch Glueck gut aussieht.
Dieses Modul prueft deshalb ehrlich, ob ein Ergebnis mehr ist als Zufall:

1. Exakter Test je Regel: Wie wahrscheinlich ist es, dass eine Regel OHNE jeden Vorteil mindestens so viele Ziele erreicht?
   (Ohne Vorteil gewinnt ein Trade mit Stop 1 R und Ziel R:R nur mit Wahrscheinlichkeit 1 / (1 + R:R). Bei R:R 2 sind das 33,3 %.)
2. Korrektur fuer viele Tests (Holm und Benjamini-Hochberg): Wer 130 Dinge probiert, darf nicht mit der 5-%-Schwelle fuer EINEN Test urteilen.
3. Best-of-N-Test: Wie gut ist die BESTE von N Zufallsregeln typischerweise? Ist unsere beste Regel besser als das?
4. Monte-Carlo je Bot: Trades tausendfach neu mischen und die Spanne fuer Endergebnis und groessten Rueckgang zeigen.
5. Sharpe-Ratio und Deflated Sharpe Ratio (Sharpe, korrigiert um die Zahl der Versuche).
Alles wird bei jedem Lauf aus den Trades neu berechnet. Feste Zufallszahlen (Seed), damit gleiche Daten gleiche Ergebnisse geben."""
import bisect, math, random
from datetime import datetime
from statistics import NormalDist

ALPHA = 0.05          # Schwelle fuer "besteht" nach Korrektur (Holm)
FDR = 0.10            # Schwelle fuer "Hinweis" (Benjamini-Hochberg, erwarteter Anteil falscher Funde)
MIN_ANZEIGE = 10      # darunter: zu wenig Trades fuer irgendein Urteil
MIN_URTEIL = 30       # ab hier darf eine Regel als "besteht" oder "Hinweis" gelten
SIMS_BEST = 3000      # Zufallslaeufe fuer den Best-of-N-Test
MC_MIN = 10           # Monte-Carlo je Bot ab dieser Zahl Trades
SEED = 20261205
QUELLEN = ["Original", "Mit Lernen", "Ausstiegs-Test", "Phasen-Filter"]
NV = NormalDist()


# ---------------------------------------------------------------- Wahrscheinlichkeiten
def pmf_homogen(n, p):
    """Verteilung der Zahl der Siege bei n gleichen Versuchen (Binomial), exakt ueber Log-Gamma."""
    if n == 0:
        return [1.0]
    if p <= 0:
        return [1.0] + [0.0] * n
    if p >= 1:
        return [0.0] * n + [1.0]
    lp, lq, lg = math.log(p), math.log(1 - p), math.lgamma
    return [math.exp(lg(n + 1) - lg(k + 1) - lg(n - k + 1) + k * lp + (n - k) * lq) for k in range(n + 1)]


def pmf_ungleich(ps):
    """Verteilung der Zahl der Siege bei unterschiedlichen Chancen (Poisson-Binomial), exakt per Faltung."""
    pm = [1.0]
    for p in ps:
        neu = [0.0] * (len(pm) + 1)
        for k, v in enumerate(pm):
            neu[k] += v * (1 - p); neu[k + 1] += v * p
        pm = neu
    return pm


def pmf(ps):
    if not ps:
        return [1.0]
    if max(ps) - min(ps) < 1e-9:
        return pmf_homogen(len(ps), ps[0])
    if len(ps) <= 600:
        return pmf_ungleich(ps)
    mu = sum(ps); sd = math.sqrt(sum(p * (1 - p) for p in ps))      # sehr viele Trades: Normal-Naeherung
    return [NV.cdf((k + .5 - mu) / sd) - NV.cdf((k - .5 - mu) / sd) for k in range(len(ps) + 1)]


def tail_ge(pm, w):
    """Wahrscheinlichkeit, dass es mindestens w Siege gibt."""
    if w <= 0:
        return 1.0
    return min(1.0, sum(reversed(pm[w:])))


def holm(ps):
    """Holm-Korrektur (kontrolliert die Wahrscheinlichkeit, dass auch nur ein Fehlfund dabei ist)."""
    m = len(ps); order = sorted(range(m), key=lambda i: ps[i]); adj = [1.0] * m; lauf = 0.0
    for rang, i in enumerate(order):
        lauf = max(lauf, min(1.0, (m - rang) * ps[i])); adj[i] = lauf
    return adj


def benjamini_hochberg(ps):
    """Benjamini-Hochberg (kontrolliert den erwarteten ANTEIL falscher Funde unter den Treffern)."""
    m = len(ps); order = sorted(range(m), key=lambda i: -ps[i]); adj = [1.0] * m; lauf = 1.0
    for pos, i in enumerate(order):
        lauf = min(lauf, ps[i] * m / float(m - pos)); adj[i] = min(1.0, lauf)
    return adj


# ---------------------------------------------------------------- Kandidaten (alles, was wir probiert haben)
def kandidat(name, quelle, n, w, ps, rr, c, mean_r):
    k = dict(name=name, quelle=quelle, n=n, w=w, rr=rr, c=c, mean_r=mean_r)
    k["pmf"] = pmf(ps) if n else [1.0]
    k["p"] = tail_ge(k["pmf"], w) if n else 1.0
    return k


def aus_trades(name, quelle, trades, fee):
    zu = [x for x in trades if x["ergebnis"] != "offen" and x.get("risiko_pct")]
    n = len(zu)
    if not n:
        return kandidat(name, quelle, 0, 0, [], 0.0, 0.0, None)
    w = sum(1 for x in zu if x["ergebnis"] == "Ziel")
    c = sum(fee / x["risiko_pct"] for x in zu) / n
    rs = [(x["rr"] if x["ergebnis"] == "Ziel" else -1.0) - fee / x["risiko_pct"] for x in zu]
    return kandidat(name, quelle, n, w, [1.0 / (1.0 + x["rr"]) for x in zu], sum(x["rr"] for x in zu) / n, c, sum(rs) / n)


def aus_ausstieg(name, st, zi, s):
    n = s["n"]
    if not n:
        return None
    rr = float(zi) / st; w = s["ziel"]
    c = (w / float(n)) * (rr + 1.0) - 1.0 - s["erwartung"]         # Kosten je Trade, aus Trefferquote und Ø R zurueckgerechnet
    return kandidat("%s (Stop %.1f / Ziel %.1f ATR)" % (name, st, zi), 2, n, w, [1.0 / (1.0 + rr)] * n, rr, c, s["erwartung"])


# ---------------------------------------------------------------- Best-of-N
def beste_von_n(kand, sims=SIMS_BEST, seed=SEED):
    """Wie auffaellig ist die AUFFAELLIGSTE von N Regeln ohne jeden Vorteil (nur Zufall, nach denselben Kosten)?
    Verglichen wird der kleinste p-Wert, nicht der hoechste Gewinn: Sonst gewinnen Regeln mit nur 10 Trades, weil sie am staerksten schwanken."""
    pool = [k for k in kand if k["n"] >= MIN_ANZEIGE and k["mean_r"] is not None]
    if len(pool) < 2:
        return None
    rnd = random.Random(seed)
    cdfs, tails = [], []
    for k in pool:
        c, cdf = 0.0, []
        for v in k["pmf"]:
            c += v; cdf.append(c)
        cdf[-1] = 1.0
        cdfs.append(cdf); tails.append([tail_ge(k["pmf"], w) for w in range(len(k["pmf"]))])
    minp = []
    for _ in range(sims):
        best = 1.0
        for cdf, tl in zip(cdfs, tails):
            v = tl[bisect.bisect_left(cdf, rnd.random())]
            if v < best:
                best = v
        minp.append(best)
    minp.sort()
    ist = min(pool, key=lambda k: (k["p"], -k["n"]))
    ueber = sum(1 for m in minp if m <= ist["p"] * (1 + 1e-9))
    x = lambda p: -math.log10(max(p, 1e-12))
    xs = [x(m) for m in minp]
    lo, hi = 0.0, max(max(xs), x(ist["p"])) + 0.3
    nb = 24; bw = (hi - lo) / nb or 1.0
    hist = [0] * nb
    for v in xs:
        hist[min(nb - 1, int((v - lo) / bw))] += 1
    q = lambda f: minp[min(sims - 1, int(f * sims))]
    return dict(pool=len(pool), sims=sims, beste=ist["name"], beste_r=round(ist["mean_r"], 3), beste_n=ist["n"], beste_p=round(ist["p"], 5),
                beste_x=round(x(ist["p"]), 2), p=round((ueber + 1.0) / (sims + 1.0), 4), med=round(q(.5), 4), q05=round(q(.05), 5),
                lo=lo, hi=round(hi, 2), hist=hist)


# ---------------------------------------------------------------- Monte-Carlo, Sharpe, Deflated Sharpe je Bot
def monte_carlo(rets, seed=SEED):
    """Mischt die Trade-Ergebnisse (in % vom Konto) tausendfach neu (Ziehen mit Zuruecklegen) und zeigt die Spanne."""
    rets = list(rets)[-300:]
    n = len(rets)
    if n < MC_MIN:
        return None
    sims = max(200, min(1000, int(80000 / n)))
    rnd = random.Random(seed + n)
    f = [1.0 + r / 100.0 for r in rets]
    fin, dds = [], []
    for _ in range(sims):
        eq = peak = 1.0; dd = 0.0
        for j in rnd.choices(f, k=n):
            eq *= j
            if eq > peak:
                peak = eq
            elif (peak - eq) / peak > dd:
                dd = (peak - eq) / peak
        fin.append((eq - 1.0) * 100.0); dds.append(dd * 100.0)
    fin.sort(); dds.sort()
    q = lambda a, x: a[min(len(a) - 1, int(x * len(a)))]
    return dict(n=n, s=sims, f5=round(q(fin, .05), 1), f50=round(q(fin, .5), 1), f95=round(q(fin, .95), 1),
                d50=round(q(dds, .5), 1), d95=round(q(dds, .95), 1), pm=round(100.0 * sum(1 for v in fin if v < 0) / sims),
                p20=round(100.0 * sum(1 for v in dds if v >= 20) / sims))


def sharpe(rets):
    """Sharpe je Trade = Mittelwert / Streuung der Trade-Ergebnisse. Dazu Schiefe und Woelbung fuer die Deflated Sharpe Ratio."""
    n = len(rets)
    if n < 5:
        return None
    mu = sum(rets) / n
    var_s = sum((r - mu) ** 2 for r in rets) / (n - 1)
    if var_s <= 0:
        return None
    var_p = sum((r - mu) ** 2 for r in rets) / n
    sk = (sum((r - mu) ** 3 for r in rets) / n) / var_p ** 1.5
    ku = (sum((r - mu) ** 4 for r in rets) / n) / var_p ** 2
    return dict(sr=mu / math.sqrt(var_s), n=n, skew=sk, kurt=ku)


def deflated_sharpe(s, alle_sr, versuche):
    """Wahrscheinlichkeit, dass der wahre Sharpe ueber 0 liegt, nachdem man die Zahl der Versuche eingerechnet hat (Bailey / Lopez de Prado).
    Nahe 100 % = glaubwuerdig, unter 95 % = Zufall nicht ausgeschlossen."""
    if s is None or len(alle_sr) < 5 or versuche < 2 or s["n"] < MC_MIN:
        return None
    mu = sum(alle_sr) / len(alle_sr)
    v = sum((x - mu) ** 2 for x in alle_sr) / (len(alle_sr) - 1)
    emc = 0.5772156649
    sr0 = math.sqrt(v) * ((1 - emc) * NV.inv_cdf(1 - 1.0 / versuche) + emc * NV.inv_cdf(1 - 1.0 / (versuche * math.e)))
    den = 1 - s["skew"] * s["sr"] + (s["kurt"] - 1) / 4.0 * s["sr"] ** 2
    if den <= 0:
        return None
    return NV.cdf((s["sr"] - sr0) * math.sqrt(s["n"] - 1) / math.sqrt(den))


# ---------------------------------------------------------------- Gesamtauswertung
def urteil(k, adj_holm, q_bh):
    """0 zu wenig Trades, 1 Zufall nicht ausgeschlossen, 2 Vorteil vor Kosten, nach Kosten Minus, 3 Hinweis, 4 besteht, 5 vielversprechend aber zu wenig Trades."""
    if k["n"] < MIN_ANZEIGE:
        return 0
    r = k["mean_r"]
    if adj_holm <= ALPHA or q_bh <= FDR:
        if r is None or r <= 0:
            return 2
        if k["n"] < MIN_URTEIL:
            return 5
        return 4 if adj_holm <= ALPHA else 3
    return 1


def auswerten(alle, lern_erg, ausstiege, phasen, konten, fee, tage):
    """alle: [(name, trades)], lern_erg: [dict(name, lern)], ausstiege: [(name, st, zi, stat)], phasen: [(name, trades)],
    konten: dict mit 'orig' und 'lern' (jeder Eintrag hat 'rets'). Haengt mc / sr / dsr an die Konten und gibt die Daten fuer Dashboard und Notiz zurueck."""
    kand = [aus_trades(n, 0, t, fee) for n, t in alle]
    kand += [aus_trades(r["name"] + " (mit Lernen)", 1, r["lern"], fee) for r in lern_erg]
    for n, st, zi, s in ausstiege:
        k = aus_ausstieg(n, st, zi, s)
        if k:
            kand.append(k)
    kand += [aus_trades(n, 3, t, fee) for n, t in (phasen or [])]
    m = len(kand)
    p = [k["p"] for k in kand]
    ph, qb = holm(p), benjamini_hochberg(p)
    for k, a, b in zip(kand, ph, qb):
        k["ph"], k["qb"] = a, b
        k["u"] = urteil(k, a, b)
    best = beste_von_n(kand)
    # Monte-Carlo, Sharpe, Deflated Sharpe je Konto
    srs = {}
    for modus in ("orig", "lern"):
        for a in konten.get(modus, []):
            s = sharpe(a.get("rets") or [])
            srs[(modus, a["n"])] = s
    sr_liste = [s["sr"] for s in srs.values() if s and s["n"] >= MC_MIN]
    for modus in ("orig", "lern"):
        for a in konten.get(modus, []):
            rets = a.pop("rets", None) or []
            s = srs.get((modus, a["n"]))
            a["mc"] = monte_carlo(rets)
            a["sr"] = None if not s else round(s["sr"], 3)
            a["sra"] = None if (not s or s["n"] < MC_MIN or tage < 3) else round(s["sr"] * math.sqrt(s["n"] / float(tage) * 365.0), 1)
            d = deflated_sharpe(s, sr_liste, m)
            a["dsr"] = None if d is None else round(100.0 * d)
    rows = []
    for k in sorted(kand, key=lambda k: (k["p"], -(k["n"]))):
        if k["n"] < 1:
            continue
        rows.append(dict(n=k["name"], q=k["quelle"], nt=k["n"], w=k["w"], r=None if k["mean_r"] is None else round(k["mean_r"], 3),
                         p=round(k["p"], 5), ph=round(k["ph"], 4), qb=round(k["qb"], 4), u=k["u"]))
    mit = [k for k in kand if k["n"] >= MIN_ANZEIGE]
    out = dict(m=m, m_orig=len(alle), tests=rows, best=best, tage=round(tage, 1),
               erw=round(m * ALPHA, 1), roh=sum(1 for k in mit if k["p"] < ALPHA), holm=sum(1 for k in mit if k["u"] == 4),
               hinweis=sum(1 for k in mit if k["u"] in (3, 5)), kosten=sum(1 for k in mit if k["u"] == 2), mit=len(mit),
               alpha=ALPHA, fdr=FDR, min_urteil=MIN_URTEIL, quellen=QUELLEN)
    zuf = next((k for k in kand if k["name"].startswith("Zufall") and k["quelle"] == 0), None)
    if zuf and zuf["n"]:
        out["zufall"] = dict(n=zuf["n"], p=round(zuf["p"], 4), r=None if zuf["mean_r"] is None else round(zuf["mean_r"], 3))
    return out


def best_satz(b):
    if not b:
        return "Noch keine Regel mit 10 oder mehr Trades. Der Test braucht erst etwas mehr Daten."
    basis = "Die auffälligste Regel ist %s (Ø %+.2f R, %d Trades, p = %.4f). " % (b["beste"], b["beste_r"], b["beste_n"], b["beste_p"])
    if b["p"] < ALPHA:
        return basis + ("Unter %d Zufallsregeln ohne Vorteil gibt es nur in %.1f %% der Läufe eine so auffällige. "
                        "Das ist ein Hinweis auf einen echten Vorteil, aber noch kein Beweis." % (b["pool"], 100 * b["p"]))
    return basis + ("Unter %d Zufallsregeln ohne Vorteil gibt es in %.0f %% der Läufe mindestens eine so auffällige. "
                    "Das ist **kein Beleg** für einen echten Vorteil." % (b["pool"], 100 * b["p"]))


def notiz(zs, konten, vault, tz):
    """Obsidian-Notiz Zufallsschutz (wird bei jedem Lauf neu geschrieben)."""
    ordner = vault / "Lernen" / "Auswertung"; ordner.mkdir(parents=True, exist_ok=True)
    U = ["zu wenig Trades", "Zufall nicht ausgeschlossen", "Vorteil nur vor Kosten, danach Minus", "Hinweis", "**besteht**", "vielversprechend, aber zu wenig Trades"]
    b = zs["best"]
    z = ["---", "tags: [lernen, strategie-labor, zufallsschutz, statistik]", "datum: %s" % datetime.now(tz).strftime("%Y-%m-%d"), "---",
         "# Zufallsschutz: ist ein Ergebnis mehr als Glück?", "",
         "Teil von [[00 Start hier]] - [[Strategie-Vergleich]] - [[Bot-Konten]] - [[Lernen aus Fehlern]] - [[Kosten-Realismus]] - [[Marktphasen-Erkennung]] - [[Multiples Testen]] - [[Sharpe-Ratio]]", "",
         "Paper Trading, keine Anlageberatung. Stand %s. Datenbasis: %.1f Tage seit dem Reset." % (datetime.now(tz).strftime("%d.%m.%Y %H:%M"), zs["tage"]), "",
         "## Das Problem", "",
         "- Wir testen viele Regeln. Eine davon liegt immer vorne, auch wenn alle nur würfeln.",
         "- Ein Münzwurf-Bot kann nach 20 Trades +30 % haben. Das beweist nichts.",
         "- Je mehr Dinge wir probieren (Regeln, Lern-Filter, Ausstiege, Phasen-Filter), desto leichter finden wir einen Zufallstreffer.",
         "- Darum prüfen wir jedes Ergebnis gegen den Zufall, **bevor** wir es ernst nehmen.", "",
         "## Die fünf Prüfungen", "",
         "### 1. Exakter Test je Regel", "",
         "- Frage: Wie wahrscheinlich ist es, dass eine Regel **ohne jeden Vorteil** mindestens so viele Ziele erreicht wie unsere?",
         "- Ohne Vorteil gewinnt ein Trade mit Stop 1 R und Ziel 2 R nur mit Chance 1 / (1 + 2) = **33,3 %**. (Bei zufälligem Kursverlauf ist die Chance, vor dem Stop das Ziel zu treffen, genau so groß wie der Abstand zum Stop geteilt durch die Gesamtstrecke.)",
         "- Wir zählen die Siege und rechnen die exakte Wahrscheinlichkeit (Binomialtest). Das ist der **p-Wert**. Kleiner p-Wert = Zufall unwahrscheinlich.",
         "- Beispiel: 10 Trades, 8 Ziele erreicht, Chance je Trade 50 %: p = 5,5 %. Bei Chance 33,3 % wäre p noch viel kleiner.",
         "- Der Test misst den Vorteil **vor Kosten** (Trefferquote über 33,3 %). Ob nach Kosten Gewinn bleibt, zeigt Ø R. Beides zusammen zählt.", "",
         "### 2. Korrektur für viele Tests (Holm und Benjamini-Hochberg)", "",
         "- Mit der 5-%%-Schwelle gibt es bei jedem Test eine 5-%%-Chance auf einen Zufallstreffer. Bei %d Tests erwarten wir **%.1f falsche Treffer**, selbst wenn keine Regel etwas kann." % (zs["m"], zs["erw"]),
         "- **Holm:** strenge Korrektur. Die kleinsten p-Werte werden mit der Zahl der Tests malgenommen. Bestehen nach Holm heißt: Die Chance, dass **irgendein** Fehlfund dabei ist, liegt unter 5 %.",
         "- **Benjamini-Hochberg (BH):** etwas milder. Er begrenzt den erwarteten **Anteil** falscher Funde unter den Treffern auf 10 %. Das gibt einen **Hinweis**, keinen Beleg.",
         "- Wir zählen **alle** Versuche mit: Original-Regeln, Regeln mit Lernen, Ausstiegs-Tests und Phasen-Filter. Wer mehr probiert, bekommt strengere Schwellen.", "",
         "### 3. Best-of-N-Test (auffälligste Regel)", "",
         "- Frage: Wie auffällig ist die **auffälligste** von N Regeln, wenn **keine** einen Vorteil hat?",
         "- Wir würfeln %d Mal alle Regeln neu (mit ihrer echten Trade-Zahl, Chance und denselben Kosten) und merken uns jeweils den **kleinsten p-Wert**." % SIMS_BEST,
         "- Dann vergleichen wir: Ist unsere auffälligste Regel auffälliger, als es die auffälligste Zufallsregel in fast allen Läufen ist?",
         "- Wir vergleichen den p-Wert und nicht den höchsten Gewinn. Sonst würden Regeln mit 10 Trades \"gewinnen\", denn wenige Trades schwanken am stärksten. Der p-Wert rechnet die Zahl der Trades mit ein.",
         "- Die Regeln sind in Wirklichkeit untereinander verwandt (und die Lern-Varianten sind fast Kopien). Wir tun so, als wären sie unabhängig. Das macht den Test **strenger**, nicht milder.", "",
         "### 4. Monte-Carlo je Bot", "",
         "- Die Trades eines Bots werden tausendfach neu gemischt (Ziehen mit Zurücklegen). Daraus lesen wir ab, wie weit Endergebnis und größter Rückgang streuen können.",
         "- Angezeigt: Endergebnis in 5 %, 50 % und 95 % der Fälle, größter Rückgang (Mitte und schlimm), und wie oft der Bot im Minus endet.",
         "- Annahme: Trades sind voneinander unabhängig. Verlustserien in der Wirklichkeit können länger sein.",
         "- Gerechnet ab %d Trades pro Bot. Siehe [[Monte-Carlo-Simulation]]." % MC_MIN, "",
         "### 5. Sharpe und Deflated Sharpe", "",
         "- **Sharpe je Trade** = durchschnittlicher Gewinn pro Trade geteilt durch die Streuung der Trades. Je höher, desto gleichmäßiger der Gewinn. Siehe [[Sharpe-Ratio]].",
         "- **Hochgerechnet** heißt: auf ein Jahr umgerechnet nach der Trade-Häufigkeit. Bei wenigen Tagen Daten ist das unzuverlässig.",
         "- **Deflated Sharpe (DSR)** rechnet die Zahl der Versuche ein: Wie wahrscheinlich ist es, dass der wahre Sharpe über 0 liegt, obwohl wir %d Dinge probiert haben? Ab etwa **95 %%** glaubwürdig." % zs["m"], "",
         "## Ergebnis jetzt", "",
         "- Getestet: **%d Varianten** (davon %d Original-Regeln). Davon haben **%d** schon 10 oder mehr beendete Trades." % (zs["m"], zs["m_orig"], zs["mit"]),
         "- Mit der Einzel-Schwelle von 5 %% würden **%d** Varianten auffallen (erwartet durch reinen Zufall: etwa %.1f)." % (zs["roh"], zs["erw"]),
         "- Nach Holm **bestehen: %d**. Hinweise (BH oder zu wenig Trades): %d. Vorteil nur vor Kosten: %d." % (zs["holm"], zs["hinweis"], zs["kosten"]), ""]
    if zs.get("zufall"):
        zf = zs["zufall"]
        z.append("- Kontrollgruppe **Zufall**: %d Trades, p = %.2f, Ø R %s. (Sie sollte unauffällig sein. Wäre sie es nicht, stimmt etwas an unserer Rechnung nicht.)" % (zf["n"], zf["p"], "-" if zf["r"] is None else "%+.2f" % zf["r"]))
        z.append("")
    z += ["### Best-of-N", "", best_satz(b), ""]
    if b:
        z += ["- Unter %d Zufallsregeln ist die auffälligste im Schnitt (Median) bei p = %.4f, in 5 %% der Läufe sogar unter p = %.5f." % (b["pool"], b["med"], b["q05"]),
              "- Unsere auffälligste Regel: p = %.5f. Anteil der Zufallsläufe, die mindestens so auffällig sind: **%.1f %%**." % (b["beste_p"], 100 * b["p"]), ""]
    z += ["### Regeln nach p-Wert (nur mit 10 oder mehr Trades)", "",
          "| Regel | Art | Trades | Siege | Ø R | p roh | p nach Holm | q (BH) | Urteil |", "|---|---|---|---|---|---|---|---|---|"]
    zeigen = [t for t in zs["tests"] if t["nt"] >= MIN_ANZEIGE][:40]
    for t in zeigen:
        z.append("| %s | %s | %d | %d | %s | %.4f | %.3f | %.3f | %s |" % (t["n"], QUELLEN[t["q"]], t["nt"], t["w"], "-" if t["r"] is None else "%+.2f" % t["r"], t["p"], t["ph"], t["qb"], U[t["u"]]))
    if not zeigen:
        z.append("| (noch keine Regel mit 10 Trades) | | | | | | | | |")
    z += ["", "### Monte-Carlo, Sharpe und Deflated Sharpe (Original-Bots mit 10 oder mehr Trades)", "",
          "| Bot | Trades | Endergebnis 5 % / 50 % / 95 % | Größter Rückgang Mitte / schlimm | im Minus am Ende | Sharpe je Trade | hochgerechnet | Deflated Sharpe |", "|---|---|---|---|---|---|---|---|"]
    zeilen = [a for a in konten.get("orig", []) if a.get("mc")]
    zeilen.sort(key=lambda a: -(a["mc"]["f50"]))
    for a in zeilen[:40]:
        c = a["mc"]
        z.append("| %s | %d | %+.1f / %+.1f / %+.1f %% | %.1f / %.1f %% | %d %% | %s | %s | %s |" % (
            a["n"], a["nt"], c["f5"], c["f50"], c["f95"], c["d50"], c["d95"], c["pm"],
            "-" if a["sr"] is None else "%.2f" % a["sr"], "-" if a["sra"] is None else "%.1f" % a["sra"], "-" if a["dsr"] is None else "%d %%" % a["dsr"]))
    if not zeilen:
        z.append("| (noch kein Bot mit 10 Trades) | | | | | | | |")
    z += ["", "## So liest du das", "",
          "- **Besteht:** Holm unter 5 %, mindestens 30 Trades, Ø R über 0 nach Kosten. Das ist unsere Mindestanforderung, bevor eine Regel überhaupt ernst genommen wird.",
          "- **Hinweis:** Benjamini-Hochberg unter 10 %. Beobachten, nicht darauf bauen.",
          "- **Vielversprechend, aber zu wenig Trades:** Die Zahlen sind gut, aber unter 30 Trades.",
          "- **Vorteil nur vor Kosten:** Die Trefferquote ist besser als Zufall, aber Gebühren, Slippage und Funding fressen den Gewinn. Siehe [[Kosten-Realismus]].",
          "- **Zufall nicht ausgeschlossen:** Kein Beleg für einen Vorteil. Das ist der Normalfall.",
          "- Ein **besteht** ist kein Beweis für die Zukunft. Es heißt nur: Auf diesen Daten ist Zufall als Erklärung sehr unwahrscheinlich.", "",
          "## Grenzen", "",
          "- Offene Trades zählen nicht (sie sind noch nicht entschieden). Das kann die Zahlen leicht verzerren.",
          "- Der Test setzt einen zufälligen Kurs ohne Trend voraus. In langen Trendphasen können Trendregeln über 33 % kommen, ohne dass sie wirklich klug sind.",
          "- Die Daten sind kurz und enthalten vielleicht nur eine Marktphase. Darum bleibt die Regel: erst ab etwa 100 Trades und über mehrere Wochen vertrauen.",
          "- Der Walk-forward-Test mit langen Daten (mehrere Monate) ist **nicht** Teil dieser Prüfung. Siehe [[Walk-forward-Analyse]].", ""]
    (ordner / "Zufallsschutz.md").write_text("\n".join(z), encoding="utf-8")


# ---------------------------------------------------------------- Website (wird in strategie_labor.HTML eingesetzt)
HTML_KARTE = r"""<details class="card fold" id="zuf" data-fk="zuf"><summary>Zufallsschutz: ist das mehr als Glück?</summary><style>#zufb table{width:100%;border-collapse:collapse}#zufb th,#zufb td{padding:5px 8px;text-align:left;border-bottom:1px solid #1f1f1f;font-size:12px;vertical-align:middle}#zufb th{color:#9b9b9b;font-weight:500;white-space:nowrap}#zufb .u0{color:#7a7a7a}#zufb .u1{color:#bdbdbd}#zufb .u2{color:#ff5c5c}#zufb .u3,#zufb .u5{color:#25c9d3}#zufb .u4{color:#3ddc84;font-weight:600}#zufb .hist{width:100%;height:auto;max-height:150px}#zufb .kkp{display:flex;flex-wrap:wrap;gap:14px;margin:10px 0}#zufb .kkp .kpi span{display:block;color:#9b9b9b;font-size:11px}#zufb .kkp .kpi b{font-size:18px}#zufb .seg{margin:8px 0}</style><div id="zufb"></div></details>
"""

JS = r"""(function(){var box=document.getElementById("zuf"),el=document.getElementById("zufb"),Z=D.zufall;if(!box||!el)return;
 if(!Z){box.style.display="none";return}
 var showAll=false,mode="orig",ms="f50",md=-1;
 var UT=["zu wenig Trades","Zufall nicht ausgeschlossen","Vorteil nur vor Kosten, danach Minus","Hinweis","besteht","vielversprechend, aber zu wenig Trades"];
 function e(t){return String(t).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
 function nm(v,d){return v==null?"-":(v>0?"+":"")+v.toFixed(d==null?2:d)}
 function cl(v){return v>0?"pos":v<0?"neg":""}
 function pf(p){return p<0.0001?"<0,0001":p.toFixed(4).replace(".",",")}
 function hist(b){var w=600,h=110,n=b.hist.length,mx=Math.max.apply(null,b.hist),bw=w/n,s="";
  b.hist.forEach(function(c,i){var hh=mx?c/mx*(h-18):0;s+='<rect x="'+(i*bw+1).toFixed(1)+'" y="'+(h-14-hh).toFixed(1)+'" width="'+(bw-2).toFixed(1)+'" height="'+hh.toFixed(1)+'" fill="#2a3a3c"/>'});
  var x=(b.beste_x-b.lo)/((b.hi-b.lo)||1)*w;
  s+='<line x1="'+x.toFixed(1)+'" x2="'+x.toFixed(1)+'" y1="2" y2="'+(h-14)+'" stroke="#25c9d3" stroke-width="2"/><text x="'+Math.min(w-4,Math.max(4,x+(x>w-190?-4:4))).toFixed(1)+'" y="12" fill="#25c9d3" font-size="11" text-anchor="'+(x>w-190?"end":"start")+'">unsere auffälligste Regel</text>';
  s+='<text x="2" y="'+(h-2)+'" fill="#7a7a7a" font-size="10">weniger auffällig</text><text x="'+(w-2)+'" y="'+(h-2)+'" fill="#7a7a7a" font-size="10" text-anchor="end">auffälliger (kleineres p)</text>';
  return '<svg class="hist" viewBox="0 0 '+w+' '+h+'">'+s+'</svg>'}
 function render(){var h="",b=Z.best;
  h+='<div class="hint">Wer viele Regeln testet, findet immer eine, die nur durch Glück gut aussieht. Hier wird jedes Ergebnis gegen den <b>Zufall</b> geprüft, <b>bevor</b> man es ernst nimmt. Alle Zahlen: Paper-Trading, keine Anlageberatung.</div>';
  var k=function(t,v,c,s){return '<div class="kpi"><b'+(c?' class="'+c+'"':'')+'>'+v+'</b><span>'+t+(s?' ('+s+')':'')+'</span></div>'};
  h+='<div class="kpis kkp">'+k("Varianten getestet",Z.m,"","inkl. Lernen, Ausstiege, Phasen")+k("Zufallstreffer erwartet","≈ "+Z.erw.toFixed(1).replace(".",","),"","bei 5 % je Test")+k("Auffällig (ohne Korrektur)",Z.roh,"","von "+Z.mit+" mit 10+ Trades")+k("Bestehen nach Holm",Z.holm,Z.holm?"pos":"","streng")+k("Hinweise",Z.hinweis,Z.hinweis?"":"","BH / zu wenig Trades")+k("Nur vor Kosten gut",Z.kosten,Z.kosten?"neg":"","nach Kosten Minus")+'</div>';
  if(Z.mit==0)h+='<div class="warn" style="margin:8px 0"><b>Noch zu früh.</b> Keine Variante hat 10 beendete Trades. Der Zufallsschutz zeigt erst dann etwas, wenn Daten da sind. Das ist normal.</div>';
  h+='<div class="hint"><b>1. Best-of-N-Test:</b> Wie auffällig ist die <b>auffälligste</b> von N Regeln, wenn <b>keine</b> einen Vorteil hat? Ist unsere auffälligste Regel auffälliger als das?</div>';
  if(b){var ok=b.p<Z.alpha;h+='<div class="'+(ok?"hint":"warn")+'" style="margin:6px 0"><b class="'+(ok?"pos":"")+'">'+(ok?"Auffälliger als der Zufall (Hinweis).":"Im Zufallsbereich.")+'</b> Auffälligste Regel: '+e(b.beste)+', Ø '+nm(b.beste_r)+' R bei '+b.beste_n+' Trades, p = '+pf(b.beste_p)+'. Unter '+b.pool+' Zufallsregeln ohne Vorteil gibt es in <b>'+(100*b.p).toFixed(1).replace(".",",")+' %</b> der '+b.sims+' Läufe mindestens eine so auffällige.'+(ok?" Das ist ein Hinweis, noch kein Beweis.":" Kein Beleg für einen echten Vorteil.")+'</div>'+hist(b)+'<div class="hint" style="margin-top:0">Balken: so auffällig war die <i>auffälligste</i> Zufallsregel in '+b.sims+' Läufen (typisch p = '+pf(b.med)+'). Türkise Linie: unsere auffälligste Regel. Liegt sie rechts außerhalb der Balken, ist das ein Hinweis auf echten Vorteil. Verglichen wird der p-Wert, nicht der höchste Gewinn, weil Regeln mit wenigen Trades sonst durch Zufall oben stünden.</div>'}
  else h+='<div class="hint mut">Noch keine Regel mit 10 oder mehr Trades, darum kein Vergleich möglich.</div>';
  h+='<div class="hint" style="margin-top:14px"><b>2. Exakter Test mit Korrektur für viele Tests.</b> p = Wahrscheinlichkeit, dass eine Regel ohne jeden Vorteil mindestens so oft das Ziel trifft (ohne Vorteil: 1 von 3 bei Ziel 2 R). „Holm“ und „q“ rechnen die Zahl der Versuche ein.</div>';
  if(Z.zufall)h+='<div class="hint">Kontrollgruppe <b>Zufall</b>: '+Z.zufall.n+' Trades, p = '+pf(Z.zufall.p)+', Ø R '+nm(Z.zufall.r)+'. Sie sollte unauffällig sein.</div>';
  var T=Z.tests.filter(function(t){return showAll||t.nt>=10});
  h+='<div class="seg"><button id="zfa"'+(showAll?"":' class="on"')+'>nur ab 10 Trades</button><button id="zfb"'+(showAll?' class="on"':"")+'>alle zeigen</button></div>';
  h+='<div class="tabs2" style="max-height:420px;overflow:auto"><table><thead><tr><th>Regel</th><th>Art</th><th>Trades</th><th>Siege</th><th>Ø R</th><th>p roh</th><th>p (Holm)</th><th>q (BH)</th><th>Urteil</th></tr></thead><tbody>';
  if(!T.length)h+='<tr><td colspan="9" class="mut">Noch keine Variante mit 10 oder mehr Trades.</td></tr>';
  T.forEach(function(t){h+='<tr'+(t.nt<10?' style="opacity:.5"':'')+'><td>'+e(t.n)+'</td><td>'+Z.quellen[t.q]+'</td><td>'+t.nt+'</td><td>'+t.w+'</td><td class="'+cl(t.r)+'">'+nm(t.r)+'</td><td>'+pf(t.p)+'</td><td>'+pf(t.ph)+'</td><td>'+pf(t.qb)+'</td><td class="u'+t.u+'">'+UT[t.u]+'</td></tr>'});
  h+='</tbody></table></div><div class="hint"><b>Besteht</b> = Holm unter '+(100*Z.alpha)+' %, mindestens '+Z.min_urteil+' Trades und Ø R über 0 nach Kosten. <b>Hinweis</b> = BH-Wert unter '+(100*Z.fdr)+' %. Ein „besteht“ ist kein Beweis für die Zukunft.</div>';
  var K=D.konten;
  if(K){var A=(K[mode]||[]).filter(function(a){return a.mc});
   A.sort(function(a,b){var x=ms=="n"?a.n:ms=="f50"?a.mc.f50:ms=="d95"?a.mc.d95:ms=="pm"?a.mc.pm:ms=="sr"?(a.sr==null?-1e9:a.sr):(a.dsr==null?-1e9:a.dsr),y=ms=="n"?b.n:ms=="f50"?b.mc.f50:ms=="d95"?b.mc.d95:ms=="pm"?b.mc.pm:ms=="sr"?(b.sr==null?-1e9:b.sr):(b.dsr==null?-1e9:b.dsr);if(ms=="n")return md*String(x).localeCompare(String(y));return md*(x-y)});
   h+='<div class="hint" style="margin-top:14px"><b>3. Monte-Carlo, Sharpe und Deflated Sharpe je Bot.</b> Die Trades eines Bots werden tausendfach neu gemischt. So sieht man, wie stark Endergebnis und größter Rückgang streuen können. <b>Sharpe</b> = Gewinn pro Trade geteilt durch die Streuung. <b>Deflated Sharpe</b> rechnet die Zahl der Versuche ein: ab etwa 95 % glaubwürdig. Bots mit weniger als 10 Trades fehlen.</div>';
   h+='<div class="seg" id="zmseg"><button data-m="orig"'+(mode=="orig"?' class="on"':'')+'>Original-Regeln</button><button data-m="lern"'+(mode=="lern"?' class="on"':'')+'>Mit Lernen aus Fehlern</button></div>';
   var cs=[["n","Bot"],["x","Trades"],["f50","Endergebnis 5 % / 50 % / 95 %"],["d95","Größter Rückgang Mitte / schlimm"],["pm","Im Minus am Ende"],["sr","Sharpe je Trade"],["sa","hochgerechnet"],["dsr","Deflated Sharpe"]];
   h+='<div class="tabs2" style="max-height:420px;overflow:auto"><table><thead><tr>'+cs.map(function(c){return '<th'+(c[0]=="x"||c[0]=="sa"?'':' data-s="'+c[0]+'" style="cursor:pointer"')+'>'+c[1]+(ms==c[0]?(md<0?" ↓":" ↑"):"")+'</th>'}).join("")+'</tr></thead><tbody>';
   if(!A.length)h+='<tr><td colspan="8" class="mut">Noch kein Bot mit 10 Trades.</td></tr>';
   A.forEach(function(a){var c=a.mc;h+='<tr><td>'+e(a.n)+'</td><td>'+a.nt+'</td><td><span class="'+cl(c.f5)+'">'+nm(c.f5,1)+'</span> / <span class="'+cl(c.f50)+'">'+nm(c.f50,1)+'</span> / <span class="'+cl(c.f95)+'">'+nm(c.f95,1)+'</span> %</td><td>'+c.d50.toFixed(1)+' / <span class="'+(c.d95>=20?"neg":"")+'">'+c.d95.toFixed(1)+'</span> %</td><td>'+c.pm+' %</td><td class="'+cl(a.sr)+'">'+nm(a.sr)+'</td><td class="mut">'+(a.sra==null?"-":nm(a.sra,1))+'</td><td class="'+(a.dsr!=null&&a.dsr>=95?"pos":"")+'">'+(a.dsr==null?"-":a.dsr+" %")+'</td></tr>'});
   h+='</tbody></table></div>'}
  h+='<details class="warn" style="margin-top:10px"><summary>Wie das gerechnet wird und wo die Grenzen sind</summary><ul>'
   +'<li><b>Exakter Test:</b> Ohne Vorteil gewinnt ein Trade mit Ziel R:R nur mit Chance 1/(1+R:R) (bei 2 R: 33,3 %). Aus der Zahl der Siege folgt der p-Wert (Binomialtest, exakt).</li>'
   +'<li><b>Holm / Benjamini-Hochberg:</b> Korrektur dafür, dass '+Z.m+' Varianten getestet wurden. Holm ist streng (kein Fehlfund), BH milder (höchstens 10 % Fehlfunde unter den Treffern).</li>'
   +'<li><b>Best-of-N:</b> Alle Regeln werden mit ihrer Trade-Zahl und denselben Kosten '+(b?b.sims:3000)+' Mal ohne Vorteil neu gewürfelt, jeweils wird der kleinste p-Wert gemerkt. Die Regeln gelten als unabhängig, das macht den Test strenger.</li>'
   +'<li><b>Monte-Carlo:</b> Trades mit Zurücklegen neu ziehen. Unabhängigkeit der Trades ist angenommen, echte Verlustserien können länger sein.</li>'
   +'<li>Offene Trades zählen nicht. Bei kurzen Daten (wenige Tage, vielleicht eine Marktphase) bleibt alles vorläufig. Erst ab etwa 100 Trades pro Regel über mehrere Wochen vertrauen.</li></ul></details>';
  el.innerHTML=h;
  var a=el.querySelector("#zfa"),b2=el.querySelector("#zfb");if(a)a.onclick=function(){showAll=false;render()};if(b2)b2.onclick=function(){showAll=true;render()};
  Array.prototype.forEach.call(el.querySelectorAll("#zmseg button"),function(x){x.onclick=function(){mode=x.getAttribute("data-m");render()}});
  Array.prototype.forEach.call(el.querySelectorAll("th[data-s]"),function(t){t.onclick=function(){var k=t.getAttribute("data-s");if(ms==k)md=-md;else{ms=k;md=k=="n"?1:-1}render()}})}
 render();box.open=!!fo("zuf",0)})();
"""
