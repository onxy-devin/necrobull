// NecroBull KI-Auskunft: kleiner Dienst zwischen der Website und der KI von Cloudflare (Workers AI).
// Er braucht keinen Schluessel und speichert nichts. Was die KI wissen und wie sie antworten soll, holt er sich bei jeder Frage
// frisch von der Website (ki.json fuer Bitcoin, ki_aktien.json fuer Aktien, dazu aktien/<Kuerzel>.json je Aktie). Darum muss hier fast nie etwas geaendert werden.
const SEITE = "https://onxy-devin.github.io", ORDNER = SEITE + "/necrobull/";
const WISSEN = { btc: "ki.json", aktien: "ki_aktien.json" };
const MAX_FRAGE = 400, MAX_VERLAUF = 6, MAX_TEXT = 900, MAX_KOERPER = 12000, MAX_AKTIEN = 3;

const kopf = (mehr) => ({
  "Access-Control-Allow-Origin": SEITE, "Access-Control-Allow-Methods": "POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type",
  "Access-Control-Expose-Headers": "X-Modell", "Access-Control-Max-Age": "86400", "Vary": "Origin", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", ...mehr,
});
const json = (status, daten) => new Response(JSON.stringify(daten), { status, headers: kopf({ "Content-Type": "application/json; charset=utf-8" }) });
const text = (v, max) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, " ").trim().slice(0, max) : "");
const uhrzeit = () => "Uhrzeit: " + new Date().toLocaleString("de-DE", { timeZone: "Europe/Berlin", weekday: "long", day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" }) + " Uhr.";

async function hole(datei) {
  const r = await fetch(ORDNER + datei + "?t=" + Math.floor(Date.now() / 120000), { cf: { cacheTtl: 120, cacheEverything: true } });
  if (!r.ok) throw new Error(datei + " " + r.status);
  return r.json();
}
async function wissen(seite) {
  const k = await hole(WISSEN[seite]);
  if (!k || !k.anweisung || !k.lage || !Array.isArray(k.modelle)) throw new Error("Wissen unvollstaendig");
  return k;
}
// Was die Website ueber die genannten Aktien weiss. Fehlt eine Datei, geht es ohne sie weiter.
async function aktien(liste) {
  const s = [...new Set((Array.isArray(liste) ? liste : []).filter((x) => typeof x === "string" && /^[A-Z0-9][A-Z0-9.-]{0,11}$/.test(x)))].slice(0, MAX_AKTIEN);
  const t = await Promise.all(s.map((x) => hole("aktien/" + x + ".json").then((d) => text(d && d.wissen, 7000), () => "")));
  return t.filter(Boolean);
}

// Uhrzeit, Live-Kurs und die Stelle, an der der Besucher gerade liest. Vom Besucher kommt hier kein freier Text hinein.
function gerade(k, anfrage) {
  const z = ["# Gerade jetzt", uhrzeit()];
  const kurs = Number(anfrage.kurs);
  if (kurs > 0 && k.px > 0 && Math.abs(kurs / k.px - 1) < 0.15) z.push("Live-Kurs von BTC in diesem Moment: " + Math.round(kurs).toLocaleString("de-DE") + " $. Er gilt statt des Kurses weiter oben. Die Ergebnisse der Bots gehören zum Stand oben.");
  const [stock, bot] = text(anfrage.ort, 40).split("/");
  if (stock && Object.hasOwn(k.orte || {}, stock)) z.push("Der Besucher ist gerade " + k.orte[stock] + (bot && Object.hasOwn(k.bots || {}, bot) ? ", und liest über den Bot " + k.bots[bot] : "") + ". Fragt er nur mit „der“ oder „das hier“, meint er wahrscheinlich das.");
  return z.join("\n");
}
// Dasselbe fuer die Aktien-Seite. "lage" schreibt die Seite im Browser des Besuchers (Einstellung, letzte Funde), darum steht dabei, woher es kommt.
function geradeAktien(k, anfrage, a) {
  const z = [a.length ? "# Aktien, um die es geht\n" + a.join("\n\n") : "# Aktien, um die es geht\nZu keiner bestimmten Aktie liegen hier Zahlen vor.", "# Gerade jetzt", uhrzeit()];
  const l = text(anfrage.lage, 700), stock = text(anfrage.ort, 40).split("/")[0]; if (l) z.push("Aus dem Browser des Besuchers: " + l);
  if (stock && Object.hasOwn(k.orte || {}, stock)) z.push("Der Besucher ist gerade " + k.orte[stock] + ".");
  return z.join("\n");
}

export default {
  async fetch(req, env) {
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: kopf() });
    if (req.method === "GET") return json(200, { dienst: "necrobull-ki", ok: true, kann: Object.keys(WISSEN) });
    if (req.method !== "POST") return json(405, { fehler: "methode" });
    if (req.headers.get("Origin") !== SEITE) return json(403, { fehler: "herkunft" });

    let anfrage;
    try {
      const roh = await req.text();
      if (roh.length > MAX_KOERPER) return json(413, { fehler: "zulang" });
      anfrage = JSON.parse(roh);
    } catch { return json(400, { fehler: "anfrage" }); }
    const seite = anfrage && anfrage.seite === "aktien" ? "aktien" : "btc", auftrag = seite === "aktien" ? text(anfrage.auftrag, 20) : "", frage = text(anfrage && anfrage.frage, MAX_FRAGE);
    if (!frage && !auftrag) return json(400, { fehler: "anfrage" });

    // Bremse: je Besucher 8 Fragen pro Minute, alle zusammen 40. So kann niemand das Tageskontingent im Alleingang leeren.
    const wer = req.headers.get("CF-Connecting-IP") || "unbekannt";
    const bremse = auftrag ? env.BREMSE_AUFTRAG : env.BREMSE;                // Zusammenfassungen zu Aktien zaehlen extra, sonst waere nach acht Aktien Schluss mit Fragen
    if (bremse && !(await bremse.limit({ key: wer })).success) return json(429, { fehler: "bremse" });
    if (env.GESAMT && !(await env.GESAMT.limit({ key: "alle" })).success) return json(429, { fehler: "bremse" });

    let k, a = [];
    try { [k, a] = await Promise.all([wissen(seite), seite === "aktien" ? aktien(anfrage.aktien) : []]); } catch (e) { return json(503, { fehler: "daten" }); }
    if (auftrag) {                                                          // fester Auftrag der Seite, zum Beispiel "fazit": Anweisung und Frage kommen aus ki_aktien.json
      const f = Object.hasOwn(k.auftraege || {}, auftrag) ? k.auftraege[auftrag] : null;
      if (!f || !a.length) return json(400, { fehler: "anfrage" });
      return antworte(env, f.modelle || k.modelle, 0, [{ role: "system", content: f.anweisung + "\n\nDATEN:\n" + a[0] + "\n\n" + uhrzeit() }, { role: "user", content: f.frage }]);
    }
    const verlauf = [], alt = (Array.isArray(anfrage.verlauf) ? anfrage.verlauf : []).slice(-MAX_VERLAUF);
    for (let i = 0; i + 1 < alt.length; i++) {                              // nur ganze Paare aus Frage und Antwort, manche Modelle verlangen den Wechsel
      const f = alt[i], b = alt[i + 1]; if (!f || !b || f.r !== "f" || b.r !== "a") continue;
      const ft = text(f.t, MAX_FRAGE), at = text(b.t, MAX_TEXT); if (ft && at) verlauf.push({ role: "user", content: ft }, { role: "assistant", content: at });
    }
    const messages = [{ role: "system", content: k.anweisung + "\n\nDATEN:\n" + k.lage + "\n\n" + (seite === "aktien" ? geradeAktien(k, anfrage, a) : gerade(k, anfrage)) }, ...verlauf, { role: "user", content: frage }];
    return antworte(env, k.modelle, anfrage.versuch, messages);
  },
};

// Fragt der Reihe nach die Modelle, bis eins antwortet, und reicht seinen Datenstrom durch.
async function antworte(env, liste, versuch, messages) {
  const modelle = liste.filter((m) => m && typeof m.id === "string" && m.id.startsWith("@cf/")).slice(0, 4);
  const ab = Math.min(Math.max(0, Math.floor(Number(versuch)) || 0), Math.max(0, modelle.length - 1));
  for (const m of modelle.slice(ab)) {
    try {
      const strom = await env.AI.run(m.id, { ...(m.opt || {}), messages, stream: true });
      return new Response(strom, { headers: kopf({ "Content-Type": "text/event-stream; charset=utf-8", "X-Modell": m.id }) });
    } catch (e) {
      if (/3036|daily free allocation/i.test(String((e && e.message) || e))) return json(429, { fehler: "limit" });   // Tageskontingent leer, beginnt um 0 Uhr UTC neu
      console.log("Modell geht nicht:", m.id, String((e && e.message) || e).slice(0, 200));
    }
  }
  return json(503, { fehler: "ki" });
}
