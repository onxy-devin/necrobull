// NecroBull: Konten und Familien-Abstimmung. Laeuft im selben kleinen Dienst bei Cloudflare wie die KI (worker.js leitet /konto und /wahl hierher).
// Gespeichert wird in "Durable Objects" (im kostenlosen Tarif dabei, wird beim Hochladen von allein angelegt): "Konten" gibt es genau einmal, "Wahl" einmal je Abstimmung.
//
// Passwort: Der Browser macht daraus mit 600.000 Runden PBKDF2 und einem Zufallswert je Konto einen Schluessel. Hier kommt nur dieser Schluessel an, und gespeichert wird davon nur ein Fingerabdruck.
// E-Mail:   Sie dient nur zum Einloggen. Gespeichert wird nur ein Fingerabdruck, niemand kann daraus die Adresse ablesen. Mails verschickt der Dienst nicht.
// Vergessen: Beim Registrieren gibt es einmal einen Notfall-Code. Damit setzt man ein neues Passwort.
// Abstimmung: Wer den Code aus dem Link kennt (59 Bit Zufall), darf die Haeuser sehen und Sterne geben. Haeuser hineintun darf nur, wer eingeloggt ist.
//
// POST /konto {tu: neu | salz | rein | ich | raus | passwort | not | weg, ...}
// POST /wahl  {tu: lies | gast | stern | dabei | neu | haus | hausweg | name | loeschen | raus, ...}
import { DurableObject } from "cloudflare:workers";

const TAG = 86400000, SITZUNG = 180 * TAG, WAHL_ALT = 400 * TAG, MAX_KONTEN = 2000, MAX_WAHLEN = 20, MAX_HAEUSER = 24, MAX_LEUTE = 40, VERSUCHE = 8, SPERRE = 10 * 60000;
const ZEICHEN = "abcdefghjkmnpqrstuvwxyz23456789";                            // ohne 0, o, 1, l, i: die verwechselt man beim Abschreiben
const CODE = /^[a-z2-9]{12}$/, B64 = /^[A-Za-z0-9_-]+$/;

const enc = new TextEncoder();
const b64 = (b) => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const zufall = (n) => crypto.getRandomValues(new Uint8Array(n));
function wort(n) { let o = ""; while (o.length < n) for (const x of zufall(n * 2)) if (x < 248 && o.length < n) o += ZEICHEN[x % 31]; return o; }      // 248 = 8 x 31, darum ist jedes Zeichen gleich wahrscheinlich
const glatt = (v, max) => (typeof v === "string" ? v.replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202f\u2060-\u206f\ufeff<>]/g, " ").replace(/\s+/g, " ").trim().slice(0, max) : "");
const klein = (t) => t.normalize("NFKC").toLowerCase();
async function sha(t) { return b64(await crypto.subtle.digest("SHA-256", enc.encode(t))); }

// ================================================================ Was erlaubt ist
const NAME = /^[A-Za-zÀ-ÖØ-öø-ÿ0-9](?:[A-Za-zÀ-ÖØ-öø-ÿ0-9 ._-]{0,18}[A-Za-zÀ-ÖØ-öø-ÿ0-9])$/, MAIL = /^[^\s@<>"',;:\\()[\]]{1,64}@[^\s@<>"',;:\\()[\]]{1,180}\.[^\s@<>"',;:\\()[\].\d]{2,24}$/;
const schluessel = (v) => typeof v === "string" && v.length === 43 && B64.test(v), salzOk = (v) => typeof v === "string" && v.length === 22 && B64.test(v);

export class Konten extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env); this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS konto (id TEXT PRIMARY KEY, name TEXT NOT NULL, name_k TEXT NOT NULL UNIQUE, mail TEXT NOT NULL UNIQUE, salz TEXT NOT NULL, pw TEXT NOT NULL, notc TEXT NOT NULL, t INTEGER NOT NULL, fehl INTEGER NOT NULL DEFAULT 0, sperre INTEGER NOT NULL DEFAULT 0)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS sitzung (h TEXT PRIMARY KEY, id TEXT NOT NULL, bis INTEGER NOT NULL)");
    this.sql.exec("CREATE INDEX IF NOT EXISTS sitzung_id ON sitzung (id)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS wahl (id TEXT NOT NULL, code TEXT NOT NULL, name TEXT NOT NULL, chef INTEGER NOT NULL, t INTEGER NOT NULL, PRIMARY KEY (id, code))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS merk (k TEXT PRIMARY KEY, v TEXT NOT NULL)");
  }
  eins(q, ...w) { return this.sql.exec(q, ...w).toArray()[0] || null; }
  geheim() {                                                                  // eigener Zufallsschluessel des Dienstes, entsteht beim ersten Mal und verlaesst ihn nie
    let g = this.g || (this.eins("SELECT v FROM merk WHERE k='geheim'") || {}).v;
    if (!g) { g = b64(zufall(32)); this.sql.exec("INSERT INTO merk (k, v) VALUES ('geheim', ?)", g); }
    return (this.g = g);
  }
  async finger(art, t, bytes = 32) {
    if (!this.k) this.k = await crypto.subtle.importKey("raw", enc.encode(this.geheim()), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
    return b64((await crypto.subtle.sign("HMAC", this.k, enc.encode(art + ":" + t))).slice(0, bytes));
  }
  async suche(wer) {
    const w = klein(glatt(wer, 250)); if (!w) return null;
    return w.includes("@") ? this.eins("SELECT * FROM konto WHERE mail = ?", await this.finger("mail", w)) : this.eins("SELECT * FROM konto WHERE name_k = ?", w);
  }
  async sitzung(id) {
    const s = b64(zufall(32)), jetzt = Date.now(); this.sql.exec("DELETE FROM sitzung WHERE bis < ?", jetzt);
    const alt = this.sql.exec("SELECT h FROM sitzung WHERE id = ? ORDER BY bis DESC", id).toArray(); for (const x of alt.slice(14)) this.sql.exec("DELETE FROM sitzung WHERE h = ?", x.h);      // hoechstens 15 Geraete
    this.sql.exec("INSERT INTO sitzung (h, id, bis) VALUES (?, ?, ?)", await sha(s), id, jetzt + SITZUNG); return s;
  }
  async wer(s) {                                                              // {id, name} zu einer Sitzung oder null
    if (!schluessel(s)) return null; const h = await sha(s), x = this.eins("SELECT s.bis, k.id, k.name, k.t FROM sitzung s JOIN konto k ON k.id = s.id WHERE s.h = ?", h), jetzt = Date.now();
    if (!x || x.bis < jetzt) return null; if (x.bis < jetzt + SITZUNG - 20 * TAG) this.sql.exec("UPDATE sitzung SET bis = ? WHERE h = ?", jetzt + SITZUNG, h);
    return { id: x.id, name: x.name, t: x.t };
  }
  async da() { return this.eins("SELECT COUNT(*) AS n FROM konto").n >= 0; }

  async neu(a) {
    const name = glatt(a.name, 40), mail = klein(glatt(a.mail, 250)), jetzt = Date.now();
    if (!NAME.test(name) || name !== String(a.name).trim()) return { fehler: "nameform" }; if (!MAIL.test(mail) || mail !== klein(String(a.mail).trim())) return { fehler: "mailform" }; if (!salzOk(a.salz) || !schluessel(a.pw)) return { fehler: "anfrage" };
    if (this.eins("SELECT id FROM konto WHERE name_k = ?", klein(name))) return { fehler: "name" };
    const m = await this.finger("mail", mail); if (this.eins("SELECT id FROM konto WHERE mail = ?", m)) return { fehler: "mail" };
    if (this.eins("SELECT COUNT(*) AS n FROM konto").n >= MAX_KONTEN || this.eins("SELECT COUNT(*) AS n FROM konto WHERE t > ?", jetzt - 3600000).n >= 60) return { fehler: "voll" };
    const id = wort(12), code = wort(16), pw = await this.finger("pw:" + id, a.pw), nc = await this.finger("not:" + id, code);
    try { this.sql.exec("INSERT INTO konto (id, name, name_k, mail, salz, pw, notc, t) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", id, name, klein(name), m, a.salz, pw, nc, jetzt); } catch { return { fehler: "name" }; }      // zwei gleichzeitig: Der Zweite verliert
    return { s: await this.sitzung(id), id, name, not: code };
  }
  async salz(a) {                                                             // Gibt es das Konto nicht, kommt trotzdem immer derselbe Zufallswert. So verraet der Dienst nicht, wer hier ein Konto hat
    const k = await this.suche(a.wer); const f = await this.finger("salz", klein(glatt(a.wer, 250)), 16); return { salz: k ? k.salz : f };
  }
  gesperrt(k) { return k.sperre > Date.now() ? { fehler: "gesperrt", warte: Math.ceil((k.sperre - Date.now()) / 60000) } : null; }
  falsch(k) {
    const n = (this.eins("UPDATE konto SET fehl = fehl + 1 WHERE id = ? RETURNING fehl", k.id) || { fehl: 1 }).fehl; if (n < VERSUCHE) return { fehler: "falsch", noch: VERSUCHE - n };      // in einem Schritt, damit viele Versuche auf einmal auch alle zaehlen
    this.sql.exec("UPDATE konto SET fehl = 0, sperre = ? WHERE id = ?", Date.now() + SPERRE, k.id); return { fehler: "gesperrt", warte: SPERRE / 60000 };
  }
  gut(k) { if (k.fehl || k.sperre) this.sql.exec("UPDATE konto SET fehl = 0, sperre = 0 WHERE id = ?", k.id); }
  async rein(a) {
    const k = await this.suche(a.wer), f = await this.finger("pw:" + (k ? k.id : "niemand"), schluessel(a.pw) ? a.pw : ""); if (!k) return { fehler: "falsch" }; const z = this.gesperrt(k); if (z) return z;
    if (f !== k.pw) return this.falsch(k); this.gut(k); return { s: await this.sitzung(k.id), id: k.id, name: k.name };
  }
  async not(a) {
    const k = await this.suche(a.wer), c = klein(typeof a.code === "string" ? a.code : "").replace(/[^a-z0-9]/g, ""); if (!salzOk(a.salz) || !schluessel(a.neu)) return { fehler: "anfrage" }; if (!k) return { fehler: "falsch" }; const z = this.gesperrt(k); if (z) return z;
    if ((await this.finger("not:" + k.id, c)) !== k.notc) return this.falsch(k); const code = wort(16);
    this.sql.exec("UPDATE konto SET salz = ?, pw = ?, notc = ?, fehl = 0, sperre = 0 WHERE id = ?", a.salz, await this.finger("pw:" + k.id, a.neu), await this.finger("not:" + k.id, code), k.id);
    this.sql.exec("DELETE FROM sitzung WHERE id = ?", k.id); return { s: await this.sitzung(k.id), id: k.id, name: k.name, not: code };
  }
  async ich(a) { const w = await this.wer(a.s); return w ? { id: w.id, name: w.name, seit: w.t, l: this.wahlen(w.id) } : { fehler: "raus" }; }
  async raus(a) { const w = await this.wer(a.s); if (w) { if (a.alle) this.sql.exec("DELETE FROM sitzung WHERE id = ?", w.id); else this.sql.exec("DELETE FROM sitzung WHERE h = ?", await sha(a.s)); } return { ok: 1 }; }
  async pruefe(a, pw) {                                                       // eingeloggt und das Passwort noch einmal eingegeben
    const w = await this.wer(a.s); if (!w) return { f: { fehler: "raus" } }; const k = this.eins("SELECT * FROM konto WHERE id = ?", w.id), z = this.gesperrt(k); if (z) return { f: z };
    if (!schluessel(pw) || (await this.finger("pw:" + k.id, pw)) !== k.pw) return { f: this.falsch(k) }; this.gut(k); return { k };
  }
  async passwort(a) {
    if (!salzOk(a.salz) || !schluessel(a.neu)) return { fehler: "anfrage" }; const { k, f } = await this.pruefe(a, a.pw); if (f) return f;
    this.sql.exec("UPDATE konto SET salz = ?, pw = ? WHERE id = ?", a.salz, await this.finger("pw:" + k.id, a.neu), k.id); this.sql.exec("DELETE FROM sitzung WHERE id = ? AND h <> ?", k.id, await sha(a.s)); return { ok: 1 };
  }
  async neuerCode(a) { const { k, f } = await this.pruefe(a, a.pw); if (f) return f; const code = wort(16); this.sql.exec("UPDATE konto SET notc = ? WHERE id = ?", await this.finger("not:" + k.id, code), k.id); return { not: code }; }
  async weg(a) {                                                              // loescht das Konto ganz. Rueckgabe: die Abstimmungen, um die sich der Dienst danach kuemmert
    const { k, f } = await this.pruefe(a, a.pw); if (f) return f; const l = this.wahlen(k.id); for (const t of ["sitzung", "wahl", "konto"]) this.sql.exec("DELETE FROM " + t + " WHERE id = ?", k.id); return { ok: 1, id: k.id, l };
  }
  // ---------------------------------------------------------------- welche Abstimmungen zu einem Konto gehoeren
  wahlen(id) { return this.sql.exec("SELECT code AS c, name AS n, chef, t FROM wahl WHERE id = ? ORDER BY t DESC", id).toArray(); }
  wahlDazu(id, code, name, chef) {
    if (this.eins("SELECT code FROM wahl WHERE id = ? AND code = ?", id, code)) { this.sql.exec("UPDATE wahl SET name = ? WHERE id = ? AND code = ?", name, id, code); return true; }
    if (this.eins("SELECT COUNT(*) AS n FROM wahl WHERE id = ?", id).n >= MAX_WAHLEN) return false; this.sql.exec("INSERT INTO wahl (id, code, name, chef, t) VALUES (?, ?, ?, ?, ?)", id, code, name, chef ? 1 : 0, Date.now()); return true;
  }
  wahlWeg(id, code) { this.sql.exec("DELETE FROM wahl WHERE id = ? AND code = ?", id, code); }
  wahlFort(code) { this.sql.exec("DELETE FROM wahl WHERE code = ?", code); }
  wahlName(code, name) { this.sql.exec("UPDATE wahl SET name = ? WHERE code = ?", name, code); }
}

// ================================================================ Eine Abstimmung
const BILD = { h: /^photo-[a-z]\/[\w\/.-]{3,200}$/, b: /^(im\/)?pictures\/[\w\/.:%~+=-]{3,220}$/ }, DATUM = /^20\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;
const netz = (v) => { const u = typeof v === "string" ? v.trim().slice(0, 400) : ""; if (!/^https:\/\/[^\s"'<>\\]+$/i.test(u)) return ""; try { const x = new URL(u); return x.protocol === "https:" && x.hostname.includes(".") && !x.username && !x.password ? x.href.slice(0, 400) : ""; } catch { return ""; } };
export function haus(x) {                                                     // h Hotel oder Haus bei Tripadvisor, b Airbnb, v amtliches Verzeichnis, e selbst eingetragen
  if (!x || typeof x !== "object" || !["h", "b", "v", "e"].includes(x.t)) return null; const n = glatt(x.n, 80), i = typeof x.i === "string" ? x.i : ""; if (!n) return null;
  const o = { k: "", t: x.t, i, n, o: glatt(x.o, 70), b: "", p: glatt(x.p, 110), x: glatt(x.x, 160), g: glatt(x.g, 60), u: "", w: netz(x.w) };
  if (x.t === "h") { if (!/^\d{3,9}$/.test(i) || !/^g\d{3,9}-d\d{3,9}$/.test(x.u || "")) return null; o.u = x.u; } else if (x.t === "b") { if (!/^\d{3,20}$/.test(i)) return null; } else { if (!/^[a-z0-9]{1,16}$/.test(i)) return null; o.u = netz(x.u); }
  if (BILD[x.t] && BILD[x.t].test(x.b || "") && !x.b.includes("..")) o.b = x.b; o.k = o.t + o.i; return o;
}
const reisezeit = (a) => ({ von: DATUM.test(a.von || "") ? a.von : "", nn: Math.max(0, Math.min(60, Math.floor(Number(a.nn)) || 0)), pers: Math.max(0, Math.min(30, Math.floor(Number(a.pers)) || 0)) });

export class Wahl extends DurableObject {
  constructor(ctx, env) { super(ctx, env); this.z = null; ctx.blockConcurrencyWhile(async () => { this.z = (await ctx.storage.get("w")) || null; }); }      // Es gibt nur diesen einen Stand. Jede Aenderung passiert an ihm in einem Zug, so geht bei zwei Stimmen im selben Moment keine verloren
  w() { return this.z; }
  async merke(w) {
    this.z = w; w.v++; await this.ctx.storage.put("w", w); const a = await this.ctx.storage.getAlarm(); if (!a || a < Date.now() + WAHL_ALT - 30 * TAG) await this.ctx.storage.setAlarm(Date.now() + WAHL_ALT);
  }
  async leer() { this.z = null; await this.ctx.storage.deleteAlarm(); await this.ctx.storage.deleteAll(); }
  async alarm() { this.z = null; await this.ctx.storage.deleteAll(); }                       // gut ein Jahr nichts mehr passiert: alles weg
  zeig(w, ich) { return { v: w.v, n: w.n, von: w.von, nn: w.nn, pers: w.pers, chef: w.chef, cn: w.cn, h: w.h, p: Object.entries(w.p).map(([i, q]) => ({ i, n: q.n, s: q.s, t: q.t })), ...(ich ? { ich } : {}) }; }
  async werda(w, a) {                                                         // die Person hinter der Anfrage: eingeloggt (a.ki, vom Dienst geprueft) oder Gast mit eigenem Schluessel
    if (a.ki) return w.p["k" + a.ki] ? "k" + a.ki : ""; if (!schluessel(a.g)) return ""; const h = await sha(a.g); return (Object.entries(w.p).find(([, q]) => q.g === h) || [""])[0];
  }
  frei(w, n, ausser) { return !Object.entries(w.p).some(([i, q]) => i !== ausser && klein(q.n) === klein(n)); }

  async neu(a) {
    if (this.w()) return { fehler: "gibt" }; const h = []; for (const x of (Array.isArray(a.h) ? a.h : []).slice(0, MAX_HAEUSER)) { const o = haus(x); if (o && !h.some((y) => y.k === o.k)) h.push({ ...o, vi: "k" + a.ki, vn: a.kn, a: Date.now() }); }
    const w = { v: 0, t: Date.now(), n: glatt(a.n, 40) || "Unser Urlaub", ...reisezeit(a), chef: "k" + a.ki, cn: a.kn, h, p: { ["k" + a.ki]: { n: a.kn, t: Date.now(), s: {} } } }; await this.merke(w); return this.zeig(w, "k" + a.ki);
  }
  async lies(a) { const w = this.w(); if (!w) return { fehler: "weg" }; if (a.v === w.v) return { v: w.v, gleich: 1 }; return this.zeig(w, await this.werda(w, a)); }
  async gast(a) {                                                             // Mitmachen ohne Konto: Name, und das Geraet bekommt einen Schluessel, damit niemand anders diese Sterne aendert
    const g = b64(zufall(32)), h = await sha(g), i = "g" + wort(8), w = this.w(); if (!w) return { fehler: "weg" }; const n = glatt(a.n, 24); if (!n) return { fehler: "nameform" }; if (!this.frei(w, n)) return { fehler: "name" }; if (Object.keys(w.p).length >= MAX_LEUTE) return { fehler: "voll" };
    w.p[i] = { n, t: Date.now(), g: h, s: {} }; this.stimme(w, i, a); await this.merke(w); return { ...this.zeig(w, i), g };
  }
  stimme(w, i, a) { if (typeof a.k !== "string" || !w.h.some((x) => x.k === a.k)) return false; const p = Math.floor(Number(a.p)); if (p >= 1 && p <= 5) w.p[i].s[a.k] = p; else delete w.p[i].s[a.k]; w.p[i].t = Date.now(); return true; }
  einsteigen(w, a, h) {                                                       // mit Konto mitmachen. Hat das Geraet vorher als Gast abgestimmt (h = Fingerabdruck seines Schluessels), ziehen die Sterne um. Rueckgabe: 0 = war schon dabei, 1 = neu, -1 = voll
    const i = "k" + a.ki; let neu = 0; if (!w.p[i]) { if (Object.keys(w.p).length >= MAX_LEUTE) return -1; w.p[i] = { n: a.kn, t: Date.now(), s: {} }; neu = 1; }
    const alt = h && Object.keys(w.p).find((x) => w.p[x].g === h); if (alt) { w.p[i].s = { ...w.p[alt].s, ...w.p[i].s }; delete w.p[alt]; neu = 1; }
    if (!this.frei(w, w.p[i].n, i)) { let z = 2; while (!this.frei(w, a.kn + " " + z, i)) z++; w.p[i].n = a.kn + " " + z; }                  // ein Gast heisst schon so
    return neu;
  }
  async dabei(a) {
    const h = schluessel(a.g) ? await sha(a.g) : "", w = this.w(); if (!w) return { fehler: "weg" }; const e = this.einsteigen(w, a, h); if (e < 0) return { fehler: "voll" }; if (e) await this.merke(w); return this.zeig(w, "k" + a.ki);
  }
  async stern(a) {
    const h = schluessel(a.g) ? await sha(a.g) : "", w = this.w(); if (!w) return { fehler: "weg" }; if (!w.h.some((x) => x.k === a.k)) return { fehler: "haus" }; let i = a.ki ? "k" + a.ki : h && Object.keys(w.p).find((x) => w.p[x].g === h), neu = 0; if (!i) return { fehler: "wer" };
    if (a.ki && (neu = this.einsteigen(w, a, h)) < 0) return { fehler: "voll" }; this.stimme(w, i, a); await this.merke(w); return { ...this.zeig(w, i), ...(neu ? { neu } : {}) };
  }
  async haus(a) {
    const w = this.w(); if (!w) return { fehler: "weg" }; const o = haus(a.h), i = "k" + a.ki; if (!w.p[i]) return { fehler: "wer" }; if (!o) return { fehler: "haus" }; if (w.h.some((x) => x.k === o.k)) return { ...this.zeig(w, i), schon: 1 }; if (w.h.length >= MAX_HAEUSER) return { fehler: "vieleh" };
    w.h.push({ ...o, vi: i, vn: w.p[i].n, a: Date.now() }); if (!w.von && a.von) Object.assign(w, reisezeit(a)); await this.merke(w); return this.zeig(w, i);
  }
  async hausweg(a) {
    const w = this.w(); if (!w) return { fehler: "weg" }; const i = "k" + a.ki, x = w.h.find((y) => y.k === a.k); if (!w.p[i]) return { fehler: "wer" }; if (!x) return this.zeig(w, i); if (x.vi !== i && w.chef !== i) return { fehler: "darf" };
    w.h = w.h.filter((y) => y !== x); for (const q of Object.values(w.p)) delete q.s[x.k]; await this.merke(w); return this.zeig(w, i);
  }
  async tauf(a) { const w = this.w(); if (!w) return { fehler: "weg" }; if (w.chef !== "k" + a.ki) return { fehler: "darf" }; const n = glatt(a.n, 40); if (!n) return { fehler: "nameform" }; w.n = n; if (a.von !== undefined) Object.assign(w, reisezeit(a)); await this.merke(w); return this.zeig(w, w.chef); }
  async person(a) {                                                           // der Chef nimmt jemanden heraus, zum Beispiel einen doppelten Gast
    const w = this.w(); if (!w) return { fehler: "weg" }; if (w.chef !== "k" + a.ki) return { fehler: "darf" }; if (a.i === w.chef || !w.p[a.i]) return this.zeig(w, w.chef); delete w.p[a.i]; await this.merke(w); return this.zeig(w, w.chef);
  }
  async loeschen(a) { const w = this.w(); if (!w) return { ok: 1 }; if (w.chef !== "k" + a.ki) return { fehler: "darf" }; await this.leer(); return { ok: 1 }; }
  async raus(a) {                                                             // aussteigen. Geht der Chef, uebernimmt der naechste mit Konto, sonst ist Schluss
    const w = this.w(), i = "k" + a.ki; if (!w || !w.p[i]) return { ok: 1 }; delete w.p[i]; if (w.chef === i) { const n = Object.keys(w.p).find((x) => x[0] === "k"); if (!n) { await this.leer(); return { ok: 1, fort: 1 }; } w.chef = n; w.cn = w.p[n].n; } await this.merke(w); return { ok: 1 };
  }
}

// ================================================================ Tuer: prueft jede Anfrage und reicht sie weiter
const STATUS = { raus: 401, falsch: 401, wer: 403, darf: 403, weg: 404, name: 409, mail: 409, gibt: 409, gesperrt: 429, bremse: 429, voll: 429 };
const ORTE = { locationHint: "weur" };                                        // der Speicher soll in Westeuropa liegen, egal woher die erste Anfrage kommt
const konten = (env) => env.KONTEN.get(env.KONTEN.idFromName("alle"), ORTE), wahl = (env, c) => env.WAHLEN.get(env.WAHLEN.idFromName(c), ORTE);
let gutBis = 0;
export async function kontoGeht(env) { if (gutBis > Date.now()) return true; try { const j = !!(env.KONTEN && env.WAHLEN && (await konten(env).da())); if (j) gutBis = Date.now() + 600000; return j; } catch (e) { console.log("Konten:", String(e).slice(0, 120)); return false; } }

export async function konto(req, env, pfad, json) {
  const wer = req.headers.get("CF-Connecting-IP") || "unbekannt", bremse = pfad === "/konto" ? env.BREMSE_KONTO : env.BREMSE_WAHL;
  if (!env.KONTEN || !env.WAHLEN) return json(503, { fehler: "dienst" }); if (bremse && !(await bremse.limit({ key: wer })).success) return json(429, { fehler: "bremse" });
  let a; try { const roh = await req.text(); if (roh.length > 24000) return json(413, { fehler: "zulang" }); a = JSON.parse(roh); } catch { return json(400, { fehler: "anfrage" }); }
  if (!a || typeof a !== "object" || Array.isArray(a) || typeof a.tu !== "string") return json(400, { fehler: "anfrage" }); for (const k of ["ki", "kn"]) delete a[k];                      // wer jemand ist, sagt nur der Speicher, nie die Anfrage
  try { const r = await (pfad === "/konto" ? kontoTu(env, a) : wahlTu(env, a)); return json(r && r.fehler ? STATUS[r.fehler] || 400 : 200, r || { fehler: "anfrage" }); }
  catch (e) { console.log("Konto:", a.tu, String((e && e.message) || e).slice(0, 160)); return json(503, { fehler: "dienst" }); }
}
async function kontoTu(env, a) {
  const K = konten(env); if (["neu", "salz", "rein", "not", "ich", "raus", "passwort", "neuerCode"].includes(a.tu)) return K[a.tu](a);
  if (a.tu === "weg") { const r = await K.weg(a); if (r.ok) for (const x of r.l) { try { const q = await wahl(env, x.c).raus({ ki: r.id }); if (q.fort) await K.wahlFort(x.c); } catch (e) { console.log("Aussteigen:", String(e).slice(0, 80)); } } return r.ok ? { ok: 1 } : r; }
  return { fehler: "anfrage" };
}
async function wahlTu(env, a) {
  if (a.tu !== "neu" && !CODE.test(a.c || "")) return { fehler: "weg" };
  if (a.tu === "gast") return wahl(env, a.c).gast(a);
  const K = konten(env), ich = a.s ? await K.wer(a.s) : null; if (a.s && !ich && a.tu !== "lies") return { fehler: "raus" }; if (ich) { a.ki = ich.id; a.kn = ich.name; }
  const fort = async (r) => { if (ich && r.fehler === "weg") await K.wahlWeg(ich.id, a.c); return r; };      // gibt es nicht mehr: auch aus der Liste des Kontos nehmen
  if (a.tu === "lies" || a.tu === "stern") { const r = await fort(await wahl(env, a.c)[a.tu](a)); if (r.neu && ich) await K.wahlDazu(ich.id, a.c, r.n, r.chef === "k" + ich.id); return r; }
  if (!ich) return { fehler: "raus" };                                        // ab hier nur eingeloggt
  if (a.tu === "neu") {
    if ((await K.wahlen(ich.id)).length >= MAX_WAHLEN) return { fehler: "vielew" }; const c = wort(12), r = await wahl(env, c).neu(a); if (r.fehler) return r; await K.wahlDazu(ich.id, c, r.n, true); return { ...r, c };
  }
  const W = wahl(env, a.c);
  if (a.tu === "dabei") { const r = await fort(await W.dabei(a)); if (!r.fehler && !(await K.wahlDazu(ich.id, a.c, r.n, r.chef === "k" + ich.id))) r.vielew = 1; return r; }
  if (a.tu === "haus" || a.tu === "hausweg" || a.tu === "person") return fort(await W[a.tu](a));
  if (a.tu === "name") { const r = await W.tauf(a); if (!r.fehler) await K.wahlName(a.c, r.n); return r; }
  if (a.tu === "loeschen") { const r = await W.loeschen(a); if (!r.fehler) await K.wahlFort(a.c); return r; }
  if (a.tu === "raus") { const r = await W.raus(a); if (!r.fehler) { if (r.fort) await K.wahlFort(a.c); else await K.wahlWeg(ich.id, a.c); } return r; }
  return { fehler: "anfrage" };
}
