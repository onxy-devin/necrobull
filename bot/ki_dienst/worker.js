// NecroBull KI-Auskunft: kleiner Dienst zwischen der Website und der KI von Cloudflare (Workers AI).
// Er braucht keinen Schluessel und speichert nichts. Was die KI wissen und wie sie antworten soll, holt er sich bei jeder Frage
// frisch von der Website (ki.json, geschrieben von bot/ki.py). Darum muss hier fast nie etwas geaendert werden.
const SEITE = "https://onxy-devin.github.io";
const WISSEN = SEITE + "/necrobull/ki.json";
const MAX_FRAGE = 400, MAX_VERLAUF = 6, MAX_TEXT = 900, MAX_KOERPER = 12000;

const kopf = (mehr) => ({
  "Access-Control-Allow-Origin": SEITE, "Access-Control-Allow-Methods": "POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type",
  "Access-Control-Expose-Headers": "X-Modell", "Access-Control-Max-Age": "86400", "Vary": "Origin", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", ...mehr,
});
const json = (status, daten) => new Response(JSON.stringify(daten), { status, headers: kopf({ "Content-Type": "application/json; charset=utf-8" }) });
const text = (v, max) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, " ").trim().slice(0, max) : "");

async function wissen() {
  const r = await fetch(WISSEN + "?t=" + Math.floor(Date.now() / 120000), { cf: { cacheTtl: 120, cacheEverything: true } });
  if (!r.ok) throw new Error("ki.json " + r.status);
  const k = await r.json();
  if (!k || !k.anweisung || !k.lage || !Array.isArray(k.modelle)) throw new Error("ki.json unvollstaendig");
  return k;
}

// Uhrzeit, Live-Kurs und die Stelle, an der der Besucher gerade liest. Vom Besucher kommt hier kein freier Text hinein.
function gerade(k, anfrage) {
  const z = ["# Gerade jetzt", "Uhrzeit: " + new Date().toLocaleString("de-DE", { timeZone: "Europe/Berlin", weekday: "long", day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" }) + " Uhr."];
  const kurs = Number(anfrage.kurs);
  if (kurs > 0 && k.px > 0 && Math.abs(kurs / k.px - 1) < 0.15) z.push("Live-Kurs von BTC in diesem Moment: " + Math.round(kurs).toLocaleString("de-DE") + " $. Er gilt statt des Kurses weiter oben. Die Ergebnisse der Bots gehören zum Stand oben.");
  const [stock, bot] = text(anfrage.ort, 40).split("/");
  if (stock && Object.hasOwn(k.orte || {}, stock)) z.push("Der Besucher ist gerade " + k.orte[stock] + (bot && Object.hasOwn(k.bots || {}, bot) ? ", und liest über den Bot " + k.bots[bot] : "") + ". Fragt er nur mit „der“ oder „das hier“, meint er wahrscheinlich das.");
  return z.join("\n");
}

export default {
  async fetch(req, env) {
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: kopf() });
    if (req.method === "GET") return json(200, { dienst: "necrobull-ki", ok: true });
    if (req.method !== "POST") return json(405, { fehler: "methode" });
    if (req.headers.get("Origin") !== SEITE) return json(403, { fehler: "herkunft" });

    let anfrage;
    try {
      const roh = await req.text();
      if (roh.length > MAX_KOERPER) return json(413, { fehler: "zulang" });
      anfrage = JSON.parse(roh);
    } catch { return json(400, { fehler: "anfrage" }); }
    const frage = text(anfrage && anfrage.frage, MAX_FRAGE);
    if (!frage) return json(400, { fehler: "anfrage" });

    // Bremse: je Besucher 8 Fragen pro Minute, alle zusammen 40. So kann niemand das Tageskontingent im Alleingang leeren.
    const wer = req.headers.get("CF-Connecting-IP") || "unbekannt";
    if (env.BREMSE && !(await env.BREMSE.limit({ key: wer })).success) return json(429, { fehler: "bremse" });
    if (env.GESAMT && !(await env.GESAMT.limit({ key: "alle" })).success) return json(429, { fehler: "bremse" });

    let k;
    try { k = await wissen(); } catch (e) { return json(503, { fehler: "daten" }); }
    const verlauf = [], alt = (Array.isArray(anfrage.verlauf) ? anfrage.verlauf : []).slice(-MAX_VERLAUF);
    for (let i = 0; i + 1 < alt.length; i++) {                              // nur ganze Paare aus Frage und Antwort, manche Modelle verlangen den Wechsel
      const f = alt[i], a = alt[i + 1]; if (!f || !a || f.r !== "f" || a.r !== "a") continue;
      const ft = text(f.t, MAX_FRAGE), at = text(a.t, MAX_TEXT); if (ft && at) verlauf.push({ role: "user", content: ft }, { role: "assistant", content: at });
    }
    const messages = [{ role: "system", content: k.anweisung + "\n\nDATEN:\n" + k.lage + "\n\n" + gerade(k, anfrage) }, ...verlauf, { role: "user", content: frage }];

    const modelle = k.modelle.filter((m) => m && typeof m.id === "string" && m.id.startsWith("@cf/")).slice(0, 4);
    const ab = Math.min(Math.max(0, Math.floor(Number(anfrage.versuch)) || 0), Math.max(0, modelle.length - 1));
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
  },
};
