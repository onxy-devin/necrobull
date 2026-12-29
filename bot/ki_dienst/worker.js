// NecroBull KI-Auskunft: kleiner Dienst zwischen der Website und der KI von Cloudflare (Workers AI).
// Er braucht keinen Schluessel. Was die KI wissen und wie sie antworten soll, holt er sich frisch von der Website (ki.json fuer Bitcoin,
// ki_aktien.json fuer Aktien, dazu aktien/<Kuerzel>.json je Aktie, ki_reisen.json fuer Reisen). Darum muss hier fast nie etwas geaendert werden.
//
// POST {frage, verlauf, ...}                 Gespraech, die Antwort kommt als Datenstrom
// POST {seite:"aktien", auftrag:"tief", ..}  gruendliche Pruefung einer Aktie in mehreren Schritten (Zahlen, Meldungen, Chancen, Risiken, Leitung)
// GET  /pruefung?s=<Kuerzel>&k=<Klasse>      fertige Pruefung aus dem Speicher
// GET  /pruefungen                           Kurzliste aller fertigen Pruefungen
// GET  /hotelpreise?h=g1-d2,..&von=&bis=&p=&z=  Reisen: Preise der Buchungsseiten fuer genau diese Tage (offene Schnittstelle von Xotelo)
// GET  /hoteltage?h=g1-d2&bis=               Reisen: billige, normale und teure Tage eines Hotels
// Nachts (cron) prueft der Dienst die vordersten Aktien aus ki_plan.json, solange das kostenlose Tageskontingent reicht.
// POST /konto, POST /wahl                    Registrieren, Einloggen und Familien-Abstimmung, steht in konto.js
// Von der KI werden nur diese Pruefungen gespeichert (oeffentliche Zahlen zu Aktien), nichts ueber Besucher und keine Fragen.
import { konto, kontoGeht } from "./konto.js";
import { extraDa, extraKopf, figurZeig } from "./extra.js";
export { Konten, Wahl } from "./konto.js";

const SEITE = "https://onxy-devin.github.io", ORDNER = SEITE + "/necrobull/";
const WISSEN = { btc: "ki.json", aktien: "ki_aktien.json", reisen: "ki_reisen.json" };
const MAX_FRAGE = 400, MAX_VERLAUF = 6, MAX_TEXT = 900, MAX_KOERPER = 18000, MAX_ANGEBOTE = 5600, MAX_AKTIEN = 3, KUERZEL = /^[A-Z0-9][A-Z0-9.-]{0,17}$/;

const kopf = (mehr) => ({
  "Access-Control-Allow-Origin": SEITE, "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type",
  "Access-Control-Expose-Headers": "X-Modell, X-Fassung", "Access-Control-Max-Age": "86400", "Vary": "Origin", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", ...mehr,
});
const json = (status, daten) => new Response(JSON.stringify(daten), { status, headers: kopf({ "Content-Type": "application/json; charset=utf-8" }) });
const text = (v, max) => (typeof v === "string" ? v.replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, " ").trim().slice(0, max) : "");
const uhrzeit = () => "Uhrzeit: " + new Date().toLocaleString("de-DE", { timeZone: "Europe/Berlin", weekday: "long", day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" }) + " Uhr.";
const sek = () => Math.round(Date.now() / 1000), heute = () => new Date().toISOString().slice(0, 10);
const LIMIT = /3036|4006|daily free allocation/i;                               // Tageskontingent leer, beginnt um 0 Uhr UTC neu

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
  const s = [...new Set((Array.isArray(liste) ? liste : []).filter((x) => typeof x === "string" && KUERZEL.test(x)))].slice(0, MAX_AKTIEN);
  const t = await Promise.all(s.map((x) => hole("aktien/" + x + ".json").then((d) => text(d && d.wissen, 9000), () => "")));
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
  const l = text(anfrage.lage, 900), stock = text(anfrage.ort, 40).split("/")[0]; if (l) z.push("Aus dem Browser des Besuchers: " + l);
  if (stock && Object.hasOwn(k.orte || {}, stock)) z.push("Der Besucher ist gerade " + k.orte[stock] + ".");
  return z.join("\n");
}

// Fuer die Reise-Seite. Suche und Rechnung macht die Seite im Browser des Besuchers, weil die Liste der Hotels zu gross fuer die KI ist. Hier kommt das Ergebnis an.
function geradeReisen(k, anfrage, b) {
  const z = [b ? "Das hat die Seite für diese Frage herausgesucht und gerechnet:\n" + b : "# ANGEBOTE\nZu dieser Frage hat die Seite nichts herausgesucht.", "# Gerade jetzt", uhrzeit()];
  const l = text(anfrage.lage, 900), schalter = text(anfrage.ort, 60).split("/")[0]; if (l) z.push("Aus dem Browser des Besuchers: " + l);
  if (schalter && Object.hasOwn(k.orte || {}, schalter)) z.push("Der Besucher ist gerade " + k.orte[schalter] + ".");
  return z.join("\n");
}

export default {
  async fetch(req, env, ctx) {
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: kopf() });
    if (req.method === "GET") return lies(req, env);
    if (req.method !== "POST") return json(405, { fehler: "methode" });
    if (req.headers.get("Origin") !== SEITE) return json(403, { fehler: "herkunft" });
    const pfad = new URL(req.url).pathname; if (pfad === "/konto" || pfad === "/wahl") return konto(req, env, pfad, json, ctx, kopf);

    let anfrage;
    try {
      const roh = await req.text();
      if (roh.length > MAX_KOERPER) return json(413, { fehler: "zulang" });
      anfrage = JSON.parse(roh);
    } catch { return json(400, { fehler: "anfrage" }); }
    const seite = anfrage && ["aktien", "reisen"].includes(anfrage.seite) ? anfrage.seite : "btc", auftrag = seite === "aktien" ? text(anfrage.auftrag, 20) : "", frage = text(anfrage && anfrage.frage, MAX_FRAGE);
    if (!frage && !auftrag) return json(400, { fehler: "anfrage" });

    // Bremse: je Besucher 8 Fragen pro Minute, alle zusammen 40. So kann niemand das Tageskontingent im Alleingang leeren.
    const wer = req.headers.get("CF-Connecting-IP") || "unbekannt";
    const bremse = auftrag ? env.BREMSE_AUFTRAG : env.BREMSE;                // Auftraege zu Aktien zaehlen extra, sonst waere nach acht Aktien Schluss mit Fragen
    if (bremse && !(await bremse.limit({ key: wer })).success) return json(429, { fehler: "bremse" });
    if (env.GESAMT && !(await env.GESAMT.limit({ key: "alle" })).success) return json(429, { fehler: "bremse" });

    let k, a = [];
    try { [k, a] = await Promise.all([wissen(seite), seite === "aktien" && auftrag !== "tief" ? aktien(anfrage.aktien) : []]); } catch (e) { return json(503, { fehler: "daten" }); }
    if (auftrag === "tief") return tiefStrom(env, ctx, k, anfrage);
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
    const b = seite === "reisen" ? text(anfrage.angebote, MAX_ANGEBOTE) : "";
    const messages = [{ role: "system", content: k.anweisung + "\n\nDATEN:\n" + k.lage + "\n\n" + (seite === "reisen" ? geradeReisen(k, anfrage, b) : seite === "aktien" ? geradeAktien(k, anfrage, a) : gerade(k, anfrage)) }, ...verlauf, { role: "user", content: frage }];
    const denkt = k.modelle[0] && k.modelle[0].opt && k.modelle[0].opt.chat_template_kwargs && k.modelle[0].opt.chat_template_kwargs.enable_thinking;
    if (denkt && !(Number(anfrage.versuch) > 1)) return gruendlich(env, ctx, k.modelle, messages, a.length || /# (ANGEBOTE|RECHNUNG)/.test(b) ? messages.map((m) => m.content).join("\n") : "", seite === "reisen" ? rechnung(b) : "Dazu habe ich gerade keine sicheren Zahlen. Schau dir die Aktie in Abteilung 3 an, dort steht alles, was die Seite weiß.\n[analyse]", seite === "reisen");
    return antworte(env, k.modelle, anfrage.versuch, messages);
  },

  // Nachts: die vordersten Aktien gruendlich pruefen, solange das Tageskontingent reicht. Je Aufruf hoechstens drei, sonst reicht die Rechenzeit nicht.
  async scheduled(ereignis, env, ctx) { ctx.waitUntil(nachtschicht(env)); },
};

// ---------------------------------------------------------------- Gespraech
// Fragt der Reihe nach die Modelle, bis eins antwortet, und reicht seinen Datenstrom durch.
async function antworte(env, liste, versuch, messages) {
  const modelle = liste.filter((m) => m && typeof m.id === "string" && m.id.startsWith("@cf/")).slice(0, 4);
  const ab = Math.min(Math.max(0, Math.floor(Number(versuch)) || 0), Math.max(0, modelle.length - 1));
  for (const m of modelle.slice(ab)) {
    try {
      const strom = await env.AI.run(m.id, { ...(m.opt || {}), messages, stream: true });
      return new Response(strom, { headers: kopf({ "Content-Type": "text/event-stream; charset=utf-8", "X-Modell": m.id }) });
    } catch (e) {
      const t = String((e && e.message) || e);
      if (LIMIT.test(t)) return json(429, { fehler: "limit" });
      console.log("Modell geht nicht:", m.id, t.slice(0, 200));
    }
  }
  return json(503, { fehler: "ki" });
}

// Reise-Seite: Die Seite hat die Frage schon selbst beantwortet, nur trockener. Schreibt die KI zweimal falsche Zahlen, kommt diese Antwort.
const rechnung = (b) => { const t = (b.split("# RECHNUNG DER SEITE ZU DIESER FRAGE\n")[1] || "").split("\n\n# ")[0].trim(); return t ? t + "\n[" + (/# ANGEBOTE/.test(b) ? "hotels" : "ziele") + "]" : "Dazu habe ich gerade keine sicheren Zahlen. Frag mich noch einmal anders, oder schau an Schalter 3 bei den Zielen nach.\n[ziele]"; };

// Erst nachdenken, dann antworten: Die KI bekommt Zeit, und bei Fragen zu einer Aktie oder einem Hotel wird jede Zahl der Antwort mit den Daten verglichen.
// Der Besucher sieht solange, dass sie nachdenkt (alle paar Sekunden kommt ein Lebenszeichen).
function gruendlich(env, ctx, modelle, messages, daten, notfall, streng) {      // streng: bleibt nach dem Streichen nur ein Rest, nimmt sie lieber gleich die Antwort der Seite
  return strom(ctx, async (sende) => {
    let r = await frageModell(env, modelle, messages, (t) => t.replace(/\[[a-z]+\]/g, "").trim().length > 1);
    const falsch = daten ? fremdeZahlen(r.t, daten) : [];
    if (falsch.length) {
      const n = await frageModell(env, modelle.slice(1), [...messages, { role: "assistant", content: r.t }, { role: "user", content: "In deiner Antwort stehen Zahlen, die nicht in den DATEN vorkommen: " + falsch.join(", ") + ". Schreib die Antwort noch einmal ohne sie, ohne die Korrektur zu erwähnen." }], (t) => t.length > 20).catch((e) => { if (e.message === "limit") throw e; return null; });
      if (n) r = n; const f = fremdeZahlen(r.t, daten), ende = (r.t.match(/\[[a-z]+\]\s*$/) || [""])[0], rest = r.t.replace(/\[[a-z]+\]\s*$/, "").split("\n").map((z) => ohneFremde(z, f).trim()).filter(Boolean).join("\n"); r.t = rest.length > 20 && !(streng && f.length && rest.length < r.t.length * .6) ? rest + "\n" + ende : notfall;
    }
    sende({ response: r.t });
  });
}
// Antwort als Datenstrom, die Arbeit laeuft im Hintergrund weiter. Fehler kommen als {fehler} im Strom.
function strom(ctx, arbeite) {
  const { readable, writable } = new TransformStream(), aus = writable.getWriter(), enc = new TextEncoder(); let offen = true;
  const sende = (o) => { if (offen) aus.write(enc.encode("data: " + JSON.stringify(o) + "\n\n")).catch(() => { offen = false; }); };
  const arbeit = (async () => {
    const puls = setInterval(() => sende({ puls: 1 }), 4000);
    try { await arbeite(sende); } catch (e) { sende({ fehler: ["limit", "daten"].includes(e.message) ? e.message : "ki" }); }
    clearInterval(puls); if (offen) await aus.close().catch(() => {});
  })();
  if (ctx && ctx.waitUntil) ctx.waitUntil(arbeit);
  return new Response(readable, { headers: kopf({ "Content-Type": "text/event-stream; charset=utf-8" }) });
}

// ---------------------------------------------------------------- Speicher (Cloudflare KV). Fehlt er, geht alles auch ohne, nur wird nichts gemerkt.
const klasse = (k, w) => (k && k.klassen && Object.hasOwn(k.klassen, w) ? w : "mittel");
const speicher = (env) => (env.SPEICHER && typeof env.SPEICHER.get === "function" ? env.SPEICHER : null);
async function gemerkt(env, name) { const s = speicher(env); if (!s) return null; try { return await s.get(name, "json"); } catch { return null; } }
async function merke(env, name, wert, dauer) { const s = speicher(env); if (!s) return; try { await s.put(name, JSON.stringify(wert), { expirationTtl: Math.max(60, dauer) }); } catch (e) { console.log("Speicher:", String(e).slice(0, 120)); } }

async function lies(req, env) {
  const u = new URL(req.url);
  if (u.pathname === "/pruefungen") { const l = (await gemerkt(env, "liste")) || []; return json(200, { l: l.filter((x) => sek() - x.t < 4 * 86400) }); }
  if (u.pathname === "/pruefung") {
    const s = u.searchParams.get("s") || "", w = u.searchParams.get("k") || "mittel";
    if (!KUERZEL.test(s) || !/^[a-z]{1,10}$/.test(w)) return json(400, { fehler: "anfrage" });
    const p = await gemerkt(env, "p:" + s + ":" + w); return json(200, p || { leer: 1 });
  }
  if (u.pathname === "/figur") return figurZeig(u, kopf);
  if (u.pathname === "/hotelpreise" || u.pathname === "/hoteltage") return hotels(req, env, u);
  const kg = await kontoGeht(env); return json(200, { dienst: "necrobull-ki", ok: true, fassung: 10, kann: [...Object.keys(WISSEN), "tief", "preise", ...(kg ? ["konto", "wahl", "familie", "neue", "buero", "fach", "mit", ...(extraDa() ? ["extra"] : [])] : [])], chef: kg === 2, speicher: !!speicher(env), ...(kg && extraDa() ? { paket: extraKopf().v } : {}) });
}

// ---------------------------------------------------------------- Reisen: Hotelpreise. Die Schnittstelle von Xotelo ist offen, erlaubt aber keine Abfrage direkt aus dem Browser, darum geht sie hier durch.
const XOTELO = "https://data.xotelo.com/api/", HOTEL = /^g\d{3,9}-d\d{3,9}$/, DATUM = /^20\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;
async function xotelo(was) {
  const r = await fetch(XOTELO + was, { cf: { cacheTtl: 1200, cacheEverything: true }, signal: AbortSignal.timeout(14000) });
  if (!r.ok) throw new Error("Xotelo " + r.status);
  const j = await r.json(); if (!j || j.error || !j.result) throw new Error("Xotelo leer"); return j.result;
}
// [[Preis je Nacht und Zimmer in Euro, Buchungsseite], ...], billigster zuerst. Leer heisst: fuer diese Tage bietet niemand etwas an. Gerechnet wird wie in reisen_quellen.py.
function raten(l) {
  const o = new Map();
  for (const r of Array.isArray(l) ? l : []) {
    const p = Number(r && r.rate) + (Number(r && r.tax) || 0), n = text(String((r && r.name) || ""), 40).replace(/\.com$/, "").replace(/^Official Site$/, "Hotel direkt").slice(0, 24);
    if (p >= 8 && p <= 9000 && n && !(o.get(n) <= p)) o.set(n, p);
  }
  return [...o].sort((x, y) => x[1] - y[1]).map(([n, p]) => [Math.round(p), n]);
}
async function hotels(req, env, u) {
  if (req.headers.get("Origin") !== SEITE) return json(403, { fehler: "herkunft" });
  const q = (n) => u.searchParams.get(n) || "", h = [...new Set(q("h").split(","))].slice(0, 6), bis = q("bis"), heut = heute(), tage = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5);
  if (!h.length || !h.every((x) => HOTEL.test(x)) || !DATUM.test(bis) || tage(heut, bis) < 0 || tage(heut, bis) > 400) return json(400, { fehler: "anfrage" });
  const von = q("von"), p = Math.floor(Number(q("p"))) || 2, zi = Math.min(8, Math.max(1, Math.floor(Number(q("z"))) || 1)), preise = u.pathname === "/hotelpreise";
  if (preise && (!DATUM.test(von) || tage(heut, von) < 0 || tage(von, bis) < 1 || tage(von, bis) > 30)) return json(400, { fehler: "anfrage" });
  if (env.BREMSE_PREISE && !(await env.BREMSE_PREISE.limit({ key: req.headers.get("CF-Connecting-IP") || "unbekannt" })).success) return json(429, { fehler: "bremse" });
  if (!preise) {
    try { const r = await xotelo("heatmap?hotel_key=" + h[0] + "&chk_out=" + bis), m = r.heatmap || {}, l = (x) => (Array.isArray(x) ? x : []).filter((d) => DATUM.test(d)).slice(0, 400); return json(200, { b: l(m.cheap_price_days), n: l(m.average_price_days), t: l(m.high_price_days) }); }
    catch (e) { return json(502, { fehler: "daten" }); }
  }
  const pers = Math.min(16, Math.max(zi, p)), l = {};                            // "adults" sind alle Reisenden zusammen, der Preis gilt je Zimmer (nachgemessen am 26.12.2026)
  await Promise.all(h.map(async (x) => { try { l[x] = raten((await xotelo("rates?hotel_key=" + x + "&chk_in=" + von + "&chk_out=" + bis + "&adults=" + pers + "&rooms=" + zi + "&currency=EUR")).rates); } catch (e) { l[x] = null; console.log("Preis:", x, String(e.message || e).slice(0, 80)); } }));
  return json(200, { l, t: sek() });
}

// ---------------------------------------------------------------- Gruendliche Pruefung
// Antwort eines Modells als Text, egal in welcher Form es sie liefert. Gedanken gehoeren nicht zur Antwort.
function inhalt(r) {
  const c = r && r.choices && r.choices[0], t = r && typeof r.response === "string" ? r.response : c && c.message && typeof c.message.content === "string" ? c.message.content : c && typeof c.text === "string" ? c.text : "";
  return t.replace(/<think>[\s\S]*?(<\/think>|$)/g, "").replace(/<\|?channel\|?>\s*(thought|analysis)[\s\S]*?(<\|?channel\|?>|<channel\|>|$)/g, "").replace(/<\|[a-z_]+\|?>/g, "").replace(/\*\*|__|`/g, "").trim();
}
async function frageModell(env, modelle, messages, gut) {
  let letzter = "ki";
  for (const m of (modelle || []).filter((x) => x && typeof x.id === "string" && x.id.startsWith("@cf/")).slice(0, 5)) {
    try {
      const r = await env.AI.run(m.id, { ...(m.opt || {}), messages }), t = inhalt(r);
      if (t && (!gut || gut(t))) return { t, m: m.id, z: (r.usage && r.usage.completion_tokens) || 0 };
      console.log("Antwort unbrauchbar:", m.id, t.length);
    } catch (e) {
      const t = String((e && e.message) || e); if (LIMIT.test(t)) throw new Error("limit");
      letzter = "ki"; console.log("Modell geht nicht:", m.id, t.slice(0, 200));
    }
  }
  throw new Error(letzter);
}

// Zahlen im Text muessen woertlich in den Daten stehen. Kleine Zahlen (Aufzaehlungen, "2 Jahre") und Uebliches wie "200 Tage" sind frei.
const FREI = /^(\d|1[0-2]|50|100|200)$/, zahlen = (t) => t.match(/\d+(?:[.,]\d+)*/g) || [];
const glatt = (z) => (/^\d{1,3}(\.\d{3})+$/.test(z) ? z.replaceAll(".", "") : z);          // "1.249" und "1249" sind dieselbe Zahl
function fremdeZahlen(t, daten) { const da = new Set(zahlen(daten).flatMap((z) => [z, glatt(z)])); return [...new Set(zahlen(t).filter((z) => !da.has(z) && !da.has(glatt(z)) && !FREI.test(z)))]; }
const RAT = /(solltest|musst|kannst) du[^.]{0,60}(kaufen|verkaufen|einsteigen|aussteigen)|jetzt (kaufen|einsteigen|zugreifen)|kaufempfehlung|klarer kauf|kursziel|garantiert|wird (sicher|bestimmt|garantiert) (steigen|fallen)/i;
function ohneFremde(t, fremd) { return !fremd.length ? t : t.split(/(?<=[.!?])\s+/).filter((s) => !fremd.some((z) => zahlen(s).includes(z)) && !RAT.test(s)).join(" "); }

function lesbar(t) {                                                         // Ergebnis der Leitung: Zeilen mit festem Anfang
  const e = { kurz: "", fazit: "", dafuer: [], dagegen: [], achten: [], chance: 0, risiko: 0, daten: "" }; let an = "";
  for (const roh of t.split(/\n+/)) {
    const z = roh.replace(/^[\s\-•*#]+/, "").trim(), m = /^(KURZ|FAZIT|DAF(?:UE|Ü)R|DAGEGEN|ACHTEN|CHANCE|RISIKO|DATEN)\s*\d?\s*:\s*(.*)$/i.exec(z); if (!z) continue;
    if (!m) { if (an === "FAZIT") e.fazit += " " + z; continue; }
    an = m[1].toUpperCase().replace("Ü", "UE"); const w = m[2].replace(/^\[|\]$/g, "").trim(), n = Math.round(Number((w.match(/\d+/) || [0])[0]));
    if (an === "KURZ") e.kurz = w; else if (an === "FAZIT") e.fazit = w; else if (an === "DAFUER" && w) e.dafuer.push(w); else if (an === "DAGEGEN" && w) e.dagegen.push(w); else if (an === "ACHTEN" && w) e.achten.push(w);
    else if (an === "CHANCE") e.chance = Math.min(10, Math.max(0, n)); else if (an === "RISIKO") e.risiko = Math.min(10, Math.max(0, n)); else if (an === "DATEN") e.daten = (/gut|mittel|dünn|duenn/i.exec(w) || [""])[0].toLowerCase().replace("ue", "ü");
  }
  e.fazit = e.fazit.trim(); return e;
}
const vollstaendig = (t) => { const e = lesbar(t); return e.fazit.length > 60 && e.dafuer.length > 0 && e.dagegen.length > 0 && e.chance > 0 && e.risiko > 0; };

async function pruefeTief(env, k, sym, w, sende) {
  const P = k.tief, d = await hole("aktien/" + sym + ".json").catch(() => null), daten = text(d && d.wissen, 14000); if (!daten) throw new Error("daten");
  const t0 = Date.now(), dauer = P.klassen[w], aus = {}, rollen = []; let mod = "", mal = 0;
  const fuelle = (t) => t.replaceAll("{DAUER}", dauer), basis = "DATEN:\n" + daten + "\n\n" + uhrzeit();
  for (const gruppe of P.schritte) {
    await Promise.all(gruppe.map(async (s) => {
      sende({ s: s.id, an: 1 });
      const kollegen = rollen.map((r) => "Bericht " + r.name + ":\n" + r.t).join("\n\n"), leitung = s.id === "leitung";
      const messages = [{ role: "system", content: fuelle(s.anweisung) + "\n\n" + basis }, { role: "user", content: (kollegen ? "Das haben deine Kollegen geschrieben:\n\n" + kollegen + "\n\n" : "") + fuelle("Mach jetzt deine Aufgabe für eine Haltedauer von {DAUER}.") }];
      let r = await frageModell(env, s.modelle, messages, leitung ? vollstaendig : (t) => t.length > 30), fremd = fremdeZahlen(r.t, daten); mal++;
      if (leitung && (fremd.length || RAT.test(r.t))) {                      // einmal nachbessern lassen, danach streichen wir die Saetze
        const n = await frageModell(env, s.modelle.slice(1), [...messages, { role: "assistant", content: r.t }, { role: "user", content: P.nochmal.replace("{ZAHLEN}", fremd.join(", ") || "keine, aber ein Kaufrat") }], vollstaendig).catch((e) => { if (e.message === "limit") throw e; return null; });
        mal++; if (n && fremdeZahlen(n.t, daten).length <= fremd.length) { r = n; fremd = fremdeZahlen(n.t, daten); }
      }
      aus[s.id] = { t: r.t, fremd }; if (!leitung) { const sauber = r.t.split("\n").map((z) => ohneFremde(z, fremd)).filter((z) => z.replace(/^[\s-]+/, "").length > 12).join("\n"); aus[s.id].t = sauber || r.t; rollen.push({ id: s.id, name: s.name, t: aus[s.id].t.slice(0, 1800) }); } else mod = r.m;
      sende({ s: s.id, da: 1 });
    }));
  }
  const e = lesbar(aus.leitung.t), f = aus.leitung.fremd, putz = (x) => ohneFremde(x, f); let weg = 0;
  for (const n of ["dafuer", "dagegen", "achten"]) { const v = e[n].length; e[n] = e[n].map(putz).filter((x) => x.length > 8 && !RAT.test(x)).slice(0, 3); weg += v - e[n].length; }
  e.fazit = putz(e.fazit); if (RAT.test(e.kurz) || fremdeZahlen(e.kurz, daten).length) e.kurz = ""; if (e.fazit.length < 40) throw new Error("ki");
  const reihe = { zahlen: 0, meldungen: 1, chancen: 2, risiken: 3 };
  return { v: 1, s: sym, k: w, t: sek(), kt: d.kt || 0, px: d.px || 0, dauer: Math.round((Date.now() - t0) / 1000), mal, m: mod, ...e, zahlen: zahlen([e.kurz, e.fazit, ...e.dafuer, ...e.dagegen, ...e.achten].join(" ")).length, weg, rollen: rollen.sort((a, b) => (reihe[a.id] ?? 9) - (reihe[b.id] ?? 9)) };
}

async function tiefFertig(env, k, p) {
  await merke(env, "p:" + p.s + ":" + p.k, p, 4 * 86400);
  const l = ((await gemerkt(env, "liste")) || []).filter((x) => !(x.s === p.s && x.k === p.k) && sek() - x.t < 4 * 86400);
  l.unshift({ s: p.s, k: p.k, t: p.t, c: p.chance, r: p.risiko, z: p.kurz.slice(0, 160), px: p.px }); await merke(env, "liste", l.slice(0, 150), 5 * 86400);
}
async function zaehle(env, um) { const n = Number(await gemerkt(env, "n:" + heute())) || 0; if (um) await merke(env, "n:" + heute(), n + um, 2 * 86400); return n; }

// Auf Wunsch des Besuchers: Schritte als Datenstrom melden, am Ende das Ergebnis. Bricht er ab, wird trotzdem noch versucht, fertig zu werden.
async function tiefStrom(env, ctx, k, anfrage) {
  const s = Array.isArray(anfrage.aktien) && typeof anfrage.aktien[0] === "string" ? anfrage.aktien[0] : "", P = k.tief; if (!P || !KUERZEL.test(s)) return json(400, { fehler: "anfrage" });
  const w = klasse(P, anfrage.klasse), alt = await gemerkt(env, "p:" + s + ":" + w); if (alt && sek() - alt.t < (anfrage.neu ? 3 * 3600 : P.gilt)) return json(200, alt);
  if ((await zaehle(env, 0)) >= P.frei) return json(429, { fehler: "limit" });
  return strom(ctx, async (sende) => { await zaehle(env, 1); const p = await pruefeTief(env, k, s, w, sende); await tiefFertig(env, k, p); sende({ fertig: p }); });
}

async function nachtschicht(env) {
  if (!speicher(env)) return;
  let k, plan; try { [k, plan] = await Promise.all([wissen("aktien"), hole("ki_plan.json")]); } catch (e) { return; }
  const P = k.tief; if (!P || !Array.isArray(plan.l)) return;
  const l = (await gemerkt(env, "liste")) || [], frisch = new Set(l.filter((x) => sek() - x.t < 20 * 3600).map((x) => x.s + ":" + x.k)), offen = plan.l.filter(([s, w]) => KUERZEL.test(s) && !frisch.has(s + ":" + w));
  let n = await zaehle(env, 0);
  for (const [s, w] of offen.slice(0, 3)) {
    if (n >= P.tag) return;
    try { n = (await zaehle(env, 1)) + 1; await tiefFertig(env, k, await pruefeTief(env, k, s, klasse(P, w), () => {})); }
    catch (e) { console.log("Nachtschicht:", s, String(e.message || e).slice(0, 120)); if (e.message === "limit") return; }
  }
}
