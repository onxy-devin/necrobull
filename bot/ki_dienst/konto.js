// NecroBull: Konten und Familien-Abstimmung. Laeuft im selben kleinen Dienst bei Cloudflare wie die KI (worker.js leitet /konto und /wahl hierher).
// Gespeichert wird in "Durable Objects" (im kostenlosen Tarif dabei, wird beim Hochladen von allein angelegt): "Konten" gibt es genau einmal, "Wahl" einmal je Abstimmung.
//
// Passwort: Der Browser macht daraus mit 600.000 Runden PBKDF2 und einem Zufallswert je Konto einen Schluessel. Hier kommt nur dieser Schluessel an, und gespeichert wird davon nur ein Fingerabdruck.
// E-Mail:   Sie dient nur zum Einloggen. Gespeichert wird nur ein Fingerabdruck, niemand kann daraus die Adresse ablesen. Mails verschickt der Dienst nicht.
// Vergessen: Beim Registrieren gibt es einmal einen Notfall-Code. Damit setzt man ein neues Passwort.
// Abstimmung: Wer den Code aus dem Link kennt (59 Bit Zufall), darf die Haeuser sehen, Sterne geben, einen Satz dazu schreiben und sagen, wann er Zeit hat. Haeuser hineintun darf nur, wer eingeloggt ist.
//
// Chef: Genau ein Konto sieht, wer sich neu registriert hat (Benutzername und Uhrzeit, nie die E-Mail), und bekommt auf Wunsch sofort eine Nachricht aufs Handy (nachricht.js).
//       Welches das ist, legt ein Code fest, den es nur auf Devins Mac gibt und der nur einmal gilt (ki_einrichten.sh). Beim Hochladen kommt nur sein Fingerabdruck mit (CHEF).
//
// Buero, Bot, Spiel: Wie jemand sein Buero eingerichtet hat, sieht nur er selbst. Eigene Bots und die Bestenliste vom Spiel sehen alle, die eingeloggt sind, mit Benutzername. Hinein kommt nur, wer selbst auf den Knopf tippt.
// Wunsch: Ideen und Fehler von Besuchern. Lesen kann sie nur das Chef-Konto.
// Fach:  Was sich jemand auf der Seite merkt (Haeuser, Watchlist, Reisekasse, Laender ...), liegt in seinem eigenen Fach. Jedes Konto kommt nur an sein eigenes, auch das Chef-Konto.
//        Einzige Ausnahme ist das Fach der Zusatzseite: Das teilt sich das Chef-Konto mit der zweiten Person (Mit).
//
// Mit:   Das Chef-Konto kann genau ein anderes Konto zur Zusatzseite einladen. Es sieht dann nur diese Seite und ihr gemeinsames Fach, sonst nichts vom Chef. Dabei ist es erst, wenn es selbst Ja sagt, und beide koennen es jederzeit beenden.
// Figur: 0 bis 23 darf jeder nehmen. Ab 24 sind es die besonderen aus dem privaten Paket (extra.js), jede gehoert genau einem Konto.
//
// Runde: Zwei Leute tippen bei denselben Karten Ja oder Nein. Auflegen koennen nur das Chef-Konto und die zweite Person, zum Mitwischen reicht der Link. Eine geschlossene Runde (zu) geht nur mit diesen zwei Konten.
//
// POST /konto {tu: neu | salz | rein | ich | raus | passwort | not | figur | weg | chef | neue | melden | wunsch | wuensche | wunschtu | buero | bot | botweg | bots | spiel | fach | extra | mit, ...}
// POST /wahl  {tu: lies | gast | stern | satz | satzweg | tage | figur | dabei | neu | haus | hausweg | frist | name | loeschen | raus | runde, ...}
import { DurableObject } from "cloudflare:workers";
import { abo, ausweisNeu, sende } from "./nachricht.js";
import { extraKopf, extraPaket, figurFuer } from "./extra.js";

const TAG = 86400000, SITZUNG = 180 * TAG, WAHL_ALT = 400 * TAG, MAX_KONTEN = 2000, MAX_WAHLEN = 20, MAX_HAEUSER = 24, MAX_LEUTE = 40, MAX_SAETZE = 240, MAX_JE = 5, MAX_TAGE = 62, FIGUREN = 24, VERSUCHE = 8, SPERRE = 10 * 60000, MAX_ABOS = 8, MAX_MELDUNGEN = 6, MAX_LISTE = 200, MAX_KARTEN = 40, MAX_WUNSCH = 600, MAX_WUENSCHE = 1000, WUENSCHE_TAG = 8, MAX_BOTS = 3, BOTS_LISTE = 60, SPIEL_LISTE = 20, MAX_FACH = 120000, MAX_ALLES = 300000;
const FAECHER = ["nb_reisen", "nb_berge", "nb_kasse", "nb_aktien", "nb_weg", "nb_gesehen", "nb_orte", "nb_anfrage", "nb_extra"];          // was die Seite ablegen darf, siehe FACH in web/konto.js
const GEMEINSAM = "nb_extra";                                                 // dieses Fach teilen sich Chef und zweite Person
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
    this.sql.exec("CREATE TABLE IF NOT EXISTS figur (id TEXT PRIMARY KEY, f INTEGER NOT NULL)");      // welche Figur jemand als Profilbild hat
    this.sql.exec("CREATE TABLE IF NOT EXISTS fach (id TEXT NOT NULL, k TEXT NOT NULL, v TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (id, k))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS abo (ende TEXT PRIMARY KEY, h TEXT NOT NULL, p TEXT NOT NULL, a TEXT NOT NULL, t INTEGER NOT NULL)");      // Geraete des Chefs, die eine Nachricht bekommen. h ist die Sitzung: Wer sich dort ausloggt, bekommt auch nichts mehr
    this.sql.exec("CREATE TABLE IF NOT EXISTS wunsch (nr INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL, art TEXT NOT NULL, x TEXT NOT NULL, wo TEXT NOT NULL, t INTEGER NOT NULL, ok INTEGER NOT NULL DEFAULT 0)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS buero (id TEXT PRIMARY KEY, v TEXT NOT NULL, t INTEGER NOT NULL)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS bot (id TEXT NOT NULL, nr INTEGER NOT NULL, n TEXT NOT NULL, f INTEGER NOT NULL, r TEXT NOT NULL, t INTEGER NOT NULL, PRIMARY KEY (id, nr))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS spiel (id TEXT PRIMARY KEY, p INTEGER NOT NULL, t INTEGER NOT NULL)");
  }
  // ---------------------------------------------------------------- Fach: Gespeichertes je Konto. n zaehlt die Fassungen, damit zwei Geraete sich nicht gegenseitig ueberschreiben
  async fach(a) {                                                             // hab: welche Fassung das Geraet kennt, neu: was es geaendert hat. Zurueck kommt alles, was hier neuer ist
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; const O = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : {}), hab = O(a.hab), neu = O(a.neu), n = {}, da = {};
    const chef = this.merk("chef"), zwei = w.c || w.m, wo = (k) => (k === GEMEINSAM && w.m ? chef : w.id); let zeilen = this.sql.exec("SELECT k, n, LENGTH(v) AS l FROM fach WHERE id = ?", w.id).toArray(); if (w.m) zeilen = zeilen.filter((x) => x.k !== GEMEINSAM).concat(this.sql.exec("SELECT k, n, LENGTH(v) AS l FROM fach WHERE id = ? AND k = ?", chef, GEMEINSAM).toArray());
    const alt = Object.fromEntries(zeilen.map((x) => [x.k, x])); let summe = Object.values(alt).reduce((s, x) => s + x.l, 0);
    for (const k of FAECHER) {
      if (k === GEMEINSAM && !zwei) { n[k] = 0; continue; }
      const war = alt[k] ? alt[k].n : 0, kennt = Number.isInteger(hab[k]) ? hab[k] : 0; n[k] = war;
      if (typeof neu[k] === "string" && kennt === war) {
        const v = neu[k], mehr = summe - (alt[k] ? alt[k].l : 0) + v.length; if (v.length > MAX_FACH || mehr > MAX_ALLES) return { fehler: "vollfach" }; try { JSON.parse(v); } catch { return { fehler: "anfrage" }; }
        this.sql.exec("INSERT INTO fach (id, k, v, n) VALUES (?, ?, ?, ?) ON CONFLICT (id, k) DO UPDATE SET v = excluded.v, n = excluded.n", wo(k), k, v, war + 1); summe = mehr; n[k] = war + 1;
      } else if (kennt !== war) da[k] = (this.eins("SELECT v FROM fach WHERE id = ? AND k = ?", wo(k), k) || { v: "null" }).v;
    }
    return { ok: 1, n, da };
  }
  eins(q, ...w) { return this.sql.exec(q, ...w).toArray()[0] || null; }
  merk(k) { return (this.eins("SELECT v FROM merk WHERE k = ?", k) || {}).v || ""; }
  merke(k, v) { this.sql.exec("INSERT INTO merk (k, v) VALUES (?, ?) ON CONFLICT (k) DO UPDATE SET v = excluded.v", k, String(v)); }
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
    if (!schluessel(s)) return null; const h = await sha(s), x = this.eins("SELECT s.bis, k.id, k.name, k.t, f.f FROM sitzung s JOIN konto k ON k.id = s.id LEFT JOIN figur f ON f.id = s.id WHERE s.h = ?", h), jetzt = Date.now();
    if (!x || x.bis < jetzt) return null; if (x.bis < jetzt + SITZUNG - 20 * TAG) this.sql.exec("UPDATE sitzung SET bis = ? WHERE h = ?", jetzt + SITZUNG, h);
    return { id: x.id, name: x.name, t: x.t, h, ...(x.f === null ? {} : { f: x.f }), ...this.rolle(x.id) };
  }
  gestalt(id) { const x = this.eins("SELECT f FROM figur WHERE id = ?", id), r = this.rolle(id); return { ...(x ? { f: x.f } : {}), ...r, ...this.dazu(r) }; }
  // ---------------------------------------------------------------- Mit: das eine Konto, das der Chef zur Zusatzseite eingeladen hat. merk "mit" = {i: Konto, ja: hat es zugesagt, t: wann}
  mitWem() { let x = null; try { x = JSON.parse(this.merk("mit") || "null"); } catch { } return x && x.i ? x : null; }
  rolle(id) { if (this.merk("chef") === id) return { c: 1 }; const x = extraKopf() && this.merk("chef") ? this.mitWem() : null; return x && x.i === id ? (x.ja ? { m: 1 } : { e: 1 }) : {}; }          // c = Chef, m = zweite Person, e = eingeladen, hat noch nicht geantwortet
  dazu(r) {                                                                   // was die Seite dazu wissen muss: wie die Zusatzseite heisst, wer die andere Person ist, welche besonderen Figuren diesem Konto gehoeren
    if (!r.c && !r.m && !r.e) return {}; const k = extraKopf(), x = r.c ? this.mitWem() : null, a = r.c ? x && this.eins("SELECT id, name FROM konto WHERE id = ?", x.i) : this.eins("SELECT id, name FROM konto WHERE id = ?", this.merk("chef")), fx = figurFuer(r);
    return { ...(k ? { x: k } : {}), ...(a ? { p: { n: a.name, ...(r.c ? { i: a.id, ja: x.ja ? 1 : 0 } : { ja: r.m ? 1 : 0 }) } } : {}), ...(fx.length ? { fx } : {}) };
  }
  async mit(a) {                                                              // was: ein (i = Konto) | aus, nur der Chef. ja | nein, nur die eingeladene Person. nein geht auch spaeter noch
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; const x = this.mitWem();
    if (a.was === "ein" || a.was === "aus") {
      if (!w.c) return { fehler: "darf" }; if (a.was === "aus") { this.mitWeg(); return { ok: 1, ...this.dazu({ c: 1 }) }; }
      const k = typeof a.i === "string" ? this.eins("SELECT id FROM konto WHERE id = ?", a.i) : null; if (!k || k.id === w.id) return { fehler: "anfrage" }; if (!x || x.i !== k.id) { this.mitWeg(); this.merke("mit", JSON.stringify({ i: k.id, ja: 0, t: Date.now() })); } return { ok: 1, ...this.dazu({ c: 1 }) };
    }
    if (a.was !== "ja" && a.was !== "nein") return { fehler: "anfrage" }; if (!x || x.i !== w.id) return { fehler: "darf" };
    if (a.was === "nein") { this.mitWeg(); return { ok: 1 }; } this.merke("mit", JSON.stringify({ ...x, ja: 1, t: Date.now() })); this.sql.exec("DELETE FROM fach WHERE id = ? AND k = ?", w.id, GEMEINSAM); return { ok: 1, m: 1, ...this.dazu({ m: 1 }) };
  }
  mitWeg() { const x = this.mitWem(); this.sql.exec("DELETE FROM merk WHERE k = 'mit'"); if (x) this.sql.exec("DELETE FROM figur WHERE id = ? AND f >= ?", x.i, FIGUREN); }          // die besondere Figur geht mit
  figurOk(w, v) { return figurNr(v) >= 0 || figurFuer(w).some((q) => q.f === v) ? v : -1; }
  async figur(a) {                                                            // Rueckgabe: auch die Abstimmungen, dort zeigt der Dienst danach dieselbe Figur
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; const f = this.figurOk(w, a.f); if (f < 0) return { fehler: "anfrage" }; this.sql.exec("INSERT INTO figur (id, f) VALUES (?, ?) ON CONFLICT (id) DO UPDATE SET f = excluded.f", w.id, f); return { ok: 1, f, id: w.id, l: this.wahlen(w.id) };
  }
  async da() { return this.eins("SELECT COUNT(*) AS n FROM konto").n >= 0 ? (this.merk("chef") ? 2 : 1) : 0; }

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
    if (f !== k.pw) return this.falsch(k); this.gut(k); return { s: await this.sitzung(k.id), id: k.id, name: k.name, ...this.gestalt(k.id) };
  }
  async not(a) {
    const k = await this.suche(a.wer), c = klein(typeof a.code === "string" ? a.code : "").replace(/[^a-z0-9]/g, ""); if (!salzOk(a.salz) || !schluessel(a.neu)) return { fehler: "anfrage" }; if (!k) return { fehler: "falsch" }; const z = this.gesperrt(k); if (z) return z;
    if ((await this.finger("not:" + k.id, c)) !== k.notc) return this.falsch(k); const code = wort(16);
    this.sql.exec("UPDATE konto SET salz = ?, pw = ?, notc = ?, fehl = 0, sperre = 0 WHERE id = ?", a.salz, await this.finger("pw:" + k.id, a.neu), await this.finger("not:" + k.id, code), k.id);
    this.sql.exec("DELETE FROM sitzung WHERE id = ?", k.id); return { s: await this.sitzung(k.id), id: k.id, name: k.name, not: code, ...this.gestalt(k.id) };
  }
  async ich(a) {
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; const neu = this.erstesMal(w); if (neu) w.f = neu; return { id: w.id, name: w.name, seit: w.t, ...(w.f === undefined ? {} : { f: w.f }), ...this.rolle(w.id), ...this.dazu(w), l: this.wahlen(w.id), ...(neu ? { neuF: 1 } : {}) };
  }
  erstesMal(w) {                                                              // Das Chef-Konto bekommt seine besondere Figur einmal von allein. Danach nimmt es, welche es will
    const v = w.c && figurFuer(w)[0]; if (!v || this.merk("chefbild") === String(v.f)) return 0; this.merke("chefbild", v.f); this.sql.exec("INSERT INTO figur (id, f) VALUES (?, ?) ON CONFLICT (id) DO UPDATE SET f = excluded.f", w.id, v.f); return v.f;
  }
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
    const { k, f } = await this.pruefe(a, a.pw); if (f) return f; const l = this.wahlen(k.id); for (const t of ["sitzung", "wahl", "figur", "wunsch", "buero", "bot", "spiel", "fach", "konto"]) this.sql.exec("DELETE FROM " + t + " WHERE id = ?", k.id);
    if (this.merk("chef") === k.id) { this.mitWeg(); this.sql.exec("DELETE FROM merk WHERE k = 'chef'"); this.sql.exec("DELETE FROM abo"); } else if ((this.mitWem() || {}).i === k.id) this.mitWeg(); return { ok: 1, id: k.id, l };
  }
  // ---------------------------------------------------------------- Chef: wer neu dabei ist
  async chef(a, soll) {                                                       // soll = Fingerabdruck des Codes vom Mac. Der Code gilt genau einmal, danach nur noch ein neuer
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; if (w.c) return { ok: 1, c: 1 }; const ist = typeof a.code === "string" && /^[0-9a-f]{32}$/.test(a.code) ? await sha(a.code) : "";
    if (!ist || !soll || ist !== soll || this.merk("chefcode") === soll) return { fehler: "code" }; this.merke("chefcode", soll); this.mitWeg(); this.merke("chef", w.id); this.merke("chefsah", Date.now()); this.sql.exec("DELETE FROM abo"); return { ok: 1, c: 1 };
  }
  ungesehen() { return this.eins("SELECT COUNT(*) AS n FROM konto WHERE t > ? AND id <> ?", +this.merk("chefsah") || 0, this.merk("chef")).n; }
  async neue(a) {                                                             // die Liste. kurz: nur die Zahl und die letzten drei, fuer den Punkt am Profilbild. gesehen: ab jetzt gilt nichts mehr als neu
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; if (!w.c) return { fehler: "darf" }; const sah = +this.merk("chefsah") || 0;
    const o = { alle: this.eins("SELECT COUNT(*) AS n FROM konto WHERE id <> ?", w.id).n, neu: this.ungesehen(), wn: this.wunschNeu(), sah, l: this.sql.exec("SELECT k.id AS i, k.name AS n, k.t, f.f FROM konto k LEFT JOIN figur f ON f.id = k.id WHERE k.id <> ? ORDER BY k.t DESC LIMIT ?", w.id, a.kurz ? 3 : MAX_LISTE).toArray().map((x) => ({ i: x.i, n: x.n, t: x.t, ...(x.f === null ? {} : { f: x.f }) })) };
    if (a.gesehen) this.merke("chefsah", Date.now()); const neu = this.erstesMal(w); return { ...o, ...this.dazu(w), ...(neu || w.f !== undefined ? { f: neu || w.f } : {}), ...(neu ? { neuF: 1, id: w.id } : {}) };
  }
  // ---------------------------------------------------------------- Nachricht aufs Handy, nur fuer den Chef
  async paar() { let p = this.merk("push"); if (!p) { p = JSON.stringify(await ausweisNeu()); if (this.merk("push")) p = this.merk("push"); else this.merke("push", p); } return JSON.parse(p); }
  async melden(a) {                                                           // was: schluessel (fuer den Browser) | an | aus | probe
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; if (!w.c) return { fehler: "darf" }; if (a.was === "schluessel") return { o: (await this.paar()).o };
    const x = abo(a.abo); if (!x) return { fehler: "anfrage" }; if (a.was === "aus") { this.sql.exec("DELETE FROM abo WHERE ende = ?", x.ende); return { ok: 1 }; }
    if (a.was === "an") {
      this.sql.exec("INSERT INTO abo (ende, h, p, a, t) VALUES (?, ?, ?, ?, ?) ON CONFLICT (ende) DO UPDATE SET h = excluded.h, p = excluded.p, a = excluded.a, t = excluded.t", x.ende, w.h, x.p, x.a, Date.now());
      this.sql.exec("DELETE FROM abo WHERE ende NOT IN (SELECT ende FROM abo ORDER BY t DESC LIMIT ?)", MAX_ABOS); if (!a.probe) return { ok: 1 };
    } else if (a.was !== "probe") return { fehler: "anfrage" };
    const r = await this.schicke({ t: "Nachrichten sind an", x: "Ab jetzt meldet sich dieses Gerät, sobald sich jemand bei NecroBull registriert." }, x.ende); return r.da ? { ok: 1, da: 1 } : { fehler: "zustellung" };
  }
  async schicke(d, nur) {                                                     // an alle eingeschalteten Geraete des Chefs, bei denen er noch eingeloggt ist
    const c = this.merk("chef"); if (!c) return { da: 0 }; const l = this.sql.exec("SELECT a.ende, a.p, a.a FROM abo a JOIN sitzung s ON s.h = a.h WHERE s.id = ? AND s.bis > ?", c, Date.now()).toArray().filter((x) => !nur || x.ende === nur); if (!l.length) return { da: 0 };
    const paar = await this.paar(), r = await Promise.all(l.map((x) => sende(x, d, paar))); r.forEach((e, i) => { if (e === "fort") this.sql.exec("DELETE FROM abo WHERE ende = ?", l[i].ende); }); return { da: r.filter((e) => e === "ok").length };
  }
  async meldeNeu(id) {                                                        // laeuft gleich nach dem Registrieren. Kommen sehr viele auf einmal, gibt es eine Sammelnachricht statt Dauerklingeln
    const k = this.eins("SELECT name, t FROM konto WHERE id = ?", id), jetzt = Date.now(); if (!k || !this.merk("chef") || this.merk("chef") === id) return; let z = []; try { z = JSON.parse(this.merk("meldungen") || "[]").filter((t) => t > jetzt - 600000); } catch { }
    if (z.length >= MAX_MELDUNGEN) return; z.push(jetzt); this.merke("meldungen", JSON.stringify(z)); const n = this.eins("SELECT COUNT(*) AS n FROM konto WHERE id <> ?", this.merk("chef")).n, uhr = new Date(k.t).toLocaleTimeString("de-DE", { timeZone: "Europe/Berlin", hour: "2-digit", minute: "2-digit" });
    await this.schicke({ ...(z.length === MAX_MELDUNGEN ? { t: "Gerade kommen viele Neue", x: "Mehrere Leute haben sich kurz nacheinander registriert. Schau in die Liste." } : { t: k.name + " ist neu dabei", x: "Um " + uhr + " Uhr registriert. " + (n === 1 ? "Das ist die erste Person außer dir." : "Mit dir sind es jetzt " + (n + 1) + " Leute.") }), n: this.ungesehen() + this.wunschNeu() });
  }
  // ---------------------------------------------------------------- Wuensche und Fehler von Besuchern, nur fuer den Chef
  wunschNeu() { return this.eins("SELECT COUNT(*) AS n FROM wunsch WHERE t > ? AND id <> ?", +this.merk("wunschsah") || 0, this.merk("chef")).n; }
  async wunsch(a) {                                                           // noch = wie viele heute noch gehen
    const w = await this.wer(a.s), jetzt = Date.now(); if (!w) return { fehler: "raus" }; const x = glatt(a.x, MAX_WUNSCH), art = ["idee", "fehler", "lob"].includes(a.art) ? a.art : "idee", wo = glatt(a.wo, 40); if (x.length < 3) return { fehler: "leer" };
    const n = this.eins("SELECT COUNT(*) AS n FROM wunsch WHERE id = ? AND t > ?", w.id, jetzt - TAG).n; if (n >= WUENSCHE_TAG && !w.c) return { fehler: "viele" }; if (this.eins("SELECT nr FROM wunsch WHERE id = ? AND x = ? AND t > ?", w.id, x, jetzt - TAG)) return { ok: 1, schon: 1 };
    this.sql.exec("INSERT INTO wunsch (id, art, x, wo, t) VALUES (?, ?, ?, ?, ?)", w.id, art, x, wo, jetzt); this.sql.exec("DELETE FROM wunsch WHERE nr NOT IN (SELECT nr FROM wunsch ORDER BY ok, nr DESC LIMIT ?)", MAX_WUENSCHE);
    return { ok: 1, noch: Math.max(0, WUENSCHE_TAG - n - 1), melde: w.c ? 0 : 1, wer: w.name, art, x };
  }
  async meldeWunsch(r) { if (this.klingelt()) await this.schicke({ t: { idee: "Neue Idee", fehler: "Neuer Fehler", lob: "Ein Lob" }[r.art] + " von " + r.wer, x: r.x.length > 120 ? r.x.slice(0, 117) + "..." : r.x, n: this.ungesehen() + this.wunschNeu(), zu: "wuensche" }); }
  klingelt() { let z = []; const jetzt = Date.now(); try { z = JSON.parse(this.merk("meldungen") || "[]").filter((t) => t > jetzt - 600000); } catch { } if (z.length >= MAX_MELDUNGEN) return false; z.push(jetzt); this.merke("meldungen", JSON.stringify(z)); return true; }          // hoechstens sechs Nachrichten in zehn Minuten
  async wuensche(a) {
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; if (!w.c) return { fehler: "darf" }; const sah = +this.merk("wunschsah") || 0;
    const l = this.sql.exec("SELECT u.nr, u.id AS i, k.name AS n, f.f, u.art, u.x, u.wo, u.t, u.ok FROM wunsch u LEFT JOIN konto k ON k.id = u.id LEFT JOIN figur f ON f.id = u.id ORDER BY u.ok, u.nr DESC LIMIT ?", MAX_LISTE).toArray().map((x) => ({ ...x, n: x.n || "Konto gelöscht", f: x.f === null ? undefined : x.f })); if (a.gesehen) this.merke("wunschsah", Date.now()); return { l, sah };
  }
  async wunschtu(a) {                                                         // was: ok (erledigt) | offen | weg
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; if (!w.c) return { fehler: "darf" }; if (!Number.isInteger(a.nr)) return { fehler: "anfrage" };
    if (a.was === "weg") this.sql.exec("DELETE FROM wunsch WHERE nr = ?", a.nr); else if (a.was === "ok" || a.was === "offen") this.sql.exec("UPDATE wunsch SET ok = ? WHERE nr = ?", a.was === "ok" ? 1 : 0, a.nr); else return { fehler: "anfrage" }; return { ok: 1 };
  }
  // ---------------------------------------------------------------- Buero, eigene Bots und Mini-Spiel
  async buero(a) {                                                            // v = {Stelle: Nummer der Einrichtung}. Ohne v kommt nur zurueck, was gespeichert ist
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" };
    if (a.v !== undefined) { const v = {}; if (!a.v || typeof a.v !== "object" || Array.isArray(a.v)) return { fehler: "anfrage" }; for (const k of Object.keys(a.v).slice(0, 16)) if (/^[a-z]{1,8}$/.test(k) && Number.isInteger(a.v[k]) && a.v[k] >= 0 && a.v[k] < 60) v[k] = a.v[k]; this.sql.exec("INSERT INTO buero (id, v, t) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET v = excluded.v, t = excluded.t", w.id, JSON.stringify(v), Date.now()); }
    const x = this.eins("SELECT v, t FROM buero WHERE id = ?", w.id); return x ? { v: JSON.parse(x.v), t: x.t } : { v: null };
  }
  async bot(a) {                                                              // nr = 1 bis 3. Neue Regeln heissen: neu am Start. Nur ein anderer Name aendert den Start nicht
    const w = await this.wer(a.s), n = glatt(a.n, 30), r = regel(a.r), nr = a.nr; if (!w) return { fehler: "raus" }; const f = this.figurOk(w, a.f); if (!NAME.test(n) || n !== String(a.n).trim()) return { fehler: "nameform" }; if (!r || f < 0 || !Number.isInteger(nr) || nr < 1 || nr > MAX_BOTS) return { fehler: "anfrage" };
    const alt = this.eins("SELECT r, t FROM bot WHERE id = ? AND nr = ?", w.id, nr), j = JSON.stringify(r), t = alt && alt.r === j ? alt.t : Date.now(); this.sql.exec("INSERT INTO bot (id, nr, n, f, r, t) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (id, nr) DO UPDATE SET n = excluded.n, f = excluded.f, r = excluded.r, t = excluded.t", w.id, nr, n, f, j, t); return { ok: 1, nr, t };
  }
  async botweg(a) { const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; const i = w.c && typeof a.i === "string" ? a.i : w.id; this.sql.exec("DELETE FROM bot WHERE id = ? AND nr = ?", i, Number.isInteger(a.nr) ? a.nr : 0); return { ok: 1 }; }          // der Chef darf auch fremde herausnehmen, falls ein Name nicht geht
  async bots(a) { const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; return { l: this.sql.exec("SELECT b.id AS i, b.nr, b.n, b.f, b.r, b.t, k.name AS w FROM bot b JOIN konto k ON k.id = b.id ORDER BY (b.id = ?) DESC, b.t DESC LIMIT ?", w.id, BOTS_LISTE).toArray().map((x) => ({ ...x, r: JSON.parse(x.r) })) }; }
  async spiel(a) {                                                            // p = Punkte, nur wenn jemand sich eintragen will. Zurueck kommt immer die Bestenliste
    const w = await this.wer(a.s); if (!w) return { fehler: "raus" }; if (a.p !== undefined) { if (!Number.isInteger(a.p) || a.p < 1 || a.p > 200000) return { fehler: "anfrage" }; this.sql.exec("INSERT INTO spiel (id, p, t) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET p = excluded.p, t = excluded.t WHERE excluded.p > spiel.p", w.id, a.p, Date.now()); }
    if (a.weg) this.sql.exec("DELETE FROM spiel WHERE id = ?", w.c && typeof a.weg === "string" ? a.weg : w.id); const ich = this.eins("SELECT p, t FROM spiel WHERE id = ?", w.id);
    return { l: this.sql.exec("SELECT g.id AS i, k.name AS n, f.f, g.p, g.t FROM spiel g JOIN konto k ON k.id = g.id LEFT JOIN figur f ON f.id = g.id ORDER BY g.p DESC, g.t LIMIT ?", SPIEL_LISTE).toArray().map((x) => ({ i: x.i, n: x.n, p: x.p, t: x.t, ...(x.f === null ? {} : { f: x.f }) })), ...(ich ? { ich: ich.p, platz: this.eins("SELECT COUNT(*) AS n FROM spiel WHERE p > ? OR (p = ? AND t < ?)", ich.p, ich.p, ich.t).n + 1 } : {}) };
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
const zahlIn = (v, a, b) => typeof v === "number" && Number.isFinite(v) && v >= a && v <= b;
function regel(r) {                                                           // die Regeln eines eigenen Bots, genau diese Felder und nichts sonst (web/eigener.js)
  if (!r || typeof r !== "object" || !["btc", "eth", "sol"].includes(r.m) || !["trend", "hoch", "tief"].includes(r.a) || !zahlIn(r.n, 2, 250) || !zahlIn(r.x, 1, 60) || !zahlIn(r.sl, 0, 50) || !zahlIn(r.tp, 0, 200) || !zahlIn(r.h, 0, 120) || !zahlIn(r.e, 5, 100)) return null;
  const q = (v) => Math.round(v * 10) / 10; return { m: r.m, a: r.a, n: Math.round(r.n), x: q(r.x), sl: q(r.sl), tp: q(r.tp), h: Math.round(r.h), e: Math.round(r.e), sh: r.sh ? 1 : 0 };
}
function karte(x) {                                                           // eine Karte der Runde zu zweit: i Kennung, n Name, u Zeile darunter, x Satz, a und d kurze Zeichen fuer Bild und Marke
  if (!x || typeof x !== "object" || !/^[a-z0-9]{1,14}$/.test(x.i || "")) return null; const n = glatt(x.n, 80); return n ? { i: x.i, n, u: glatt(x.u, 70), x: glatt(x.x, 180), a: glatt(x.a, 10), d: glatt(x.d, 3) } : null;
}
const figurNr = (v) => (Number.isInteger(v) && v >= 0 && v < FIGUREN ? v : -1), tagNr = (t) => Math.round(Date.parse(t + "T00:00:00Z") / TAG);
const reisezeit = (a) => ({ von: DATUM.test(a.von || "") ? a.von : "", nn: Math.max(0, Math.min(60, Math.floor(Number(a.nn)) || 0)), pers: Math.max(0, Math.min(30, Math.floor(Number(a.pers)) || 0)) });

export class Wahl extends DurableObject {
  constructor(ctx, env) { super(ctx, env); this.z = null; ctx.blockConcurrencyWhile(async () => { this.z = (await ctx.storage.get("w")) || null; }); }      // Es gibt nur diesen einen Stand. Jede Aenderung passiert an ihm in einem Zug, so geht bei zwei Stimmen im selben Moment keine verloren
  w() { return this.z; }
  async merke(w) {
    this.z = w; w.v++; await this.ctx.storage.put("w", w); const a = await this.ctx.storage.getAlarm(); if (!a || a < Date.now() + WAHL_ALT - 30 * TAG) await this.ctx.storage.setAlarm(Date.now() + WAHL_ALT);
  }
  async leer() { this.z = null; await this.ctx.storage.deleteAlarm(); await this.ctx.storage.deleteAll(); }
  async alarm() { this.z = null; await this.ctx.storage.deleteAll(); }                       // gut ein Jahr nichts mehr passiert: alles weg
  zeig(w, ich) { return { v: w.v, n: w.n, von: w.von, nn: w.nn, pers: w.pers, chef: w.chef, cn: w.cn, h: w.h, k: w.k || [], ...(w.z ? { z: w.z } : {}), p: Object.entries(w.p).map(([i, q]) => ({ i, n: q.n, s: q.s, t: q.t, ...(q.f === undefined ? {} : { f: q.f }), ...(q.d ? { d: q.d } : {}) })), ...(ich ? { ich } : {}) }; }
  async werda(w, a) {                                                         // die Person hinter der Anfrage: eingeloggt (a.ki, vom Dienst geprueft) oder Gast mit eigenem Schluessel
    if (a.ki) return w.p["k" + a.ki] ? "k" + a.ki : ""; if (!schluessel(a.g)) return ""; const h = await sha(a.g); return (Object.entries(w.p).find(([, q]) => q.g === h) || [""])[0];
  }
  frei(w, n, ausser) { return !Object.entries(w.p).some(([i, q]) => i !== ausser && klein(q.n) === klein(n)); }

  async neu(a) {
    if (this.w()) return { fehler: "gibt" }; const h = []; for (const x of (Array.isArray(a.h) ? a.h : []).slice(0, MAX_HAEUSER)) { const o = haus(x); if (o && !h.some((y) => y.k === o.k)) h.push({ ...o, vi: "k" + a.ki, vn: a.kn, a: Date.now() }); }
    const w = { v: 0, t: Date.now(), n: glatt(a.n, 40) || "Unser Urlaub", ...reisezeit(a), chef: "k" + a.ki, cn: a.kn, h, p: { ["k" + a.ki]: { n: a.kn, t: Date.now(), s: {}, ...(a.kf === undefined ? {} : { f: a.kf }) } } }; await this.merke(w); return this.zeig(w, "k" + a.ki);
  }
  async lies(a) { const w = this.w(); if (!w) return { fehler: "weg" }; if (a.v === w.v) return { v: w.v, gleich: 1 }; return this.zeig(w, await this.werda(w, a)); }
  async gast(a) {                                                             // Mitmachen ohne Konto: Name, und das Geraet bekommt einen Schluessel, damit niemand anders diese Sterne aendert
    const g = b64(zufall(32)), h = await sha(g), i = "g" + wort(8), w = this.w(); if (!w) return { fehler: "weg" }; const n = glatt(a.n, 24); if (!n) return { fehler: "nameform" }; if (!this.frei(w, n)) return { fehler: "name" }; if (Object.keys(w.p).length >= MAX_LEUTE) return { fehler: "voll" };
    const f = figurNr(a.f); w.p[i] = { n, t: Date.now(), g: h, s: {}, ...(f < 0 ? {} : { f }) }; this.stimme(w, i, a); if (a.x) this.schreib(w, i, a); if (a.d) this.kreuze(w, i, a); await this.merke(w); return { ...this.zeig(w, i), g };          // das Erste, was jemand angetippt hat, kommt gleich mit
  }
  stimme(w, i, a) { if (typeof a.k !== "string" || !w.h.some((x) => x.k === a.k)) return false; const p = Math.floor(Number(a.p)); if (p >= 1 && p <= 5) w.p[i].s[a.k] = p; else delete w.p[i].s[a.k]; w.p[i].t = Date.now(); return true; }
  einsteigen(w, a, h) {                                                       // mit Konto mitmachen. Hat das Geraet vorher als Gast abgestimmt (h = Fingerabdruck seines Schluessels), ziehen die Sterne um. Rueckgabe: 0 = war schon dabei, 1 = neu, -1 = voll
    const i = "k" + a.ki; let neu = 0; if (!w.p[i]) { if (Object.keys(w.p).length >= MAX_LEUTE) return -1; w.p[i] = { n: a.kn, t: Date.now(), s: {}, ...(a.kf === undefined ? {} : { f: a.kf }) }; neu = 1; }
    const alt = h && Object.keys(w.p).find((x) => w.p[x].g === h); if (alt) { const q = w.p[alt], m = w.p[i]; m.s = { ...q.s, ...m.s }; if (!m.d && q.d) m.d = q.d; if (m.f === undefined && q.f !== undefined) m.f = q.f; for (const x of w.k || []) if (x.p === alt) x.p = i; delete w.p[alt]; neu = 1; }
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
  async dran(a, pruef) {                                                      // wer handelt hier? Eingeloggte steigen dabei von allein ein, Gaeste haben einen Schluessel
    const h = schluessel(a.g) ? await sha(a.g) : "", w = this.w(); if (!w) return { fehler: "weg" }; const f = pruef(w); if (f) return { fehler: f };
    if (a.ki) { const neu = this.einsteigen(w, a, h); return neu < 0 ? { fehler: "voll" } : { w, i: "k" + a.ki, neu }; } const i = h && Object.keys(w.p).find((x) => w.p[x].g === h); return i ? { w, i, neu: 0 } : { fehler: "wer" };
  }
  async fertig({ w, i, neu }) { await this.merke(w); return { ...this.zeig(w, i), ...(neu ? { neu } : {}) }; }

  // ---------------------------------------------------------------- ein Satz zu einem Haus
  schreib(w, i, a) {
    const x = glatt(a.x, 200), l = w.k || (w.k = []); if (!x || !w.h.some((y) => y.k === a.k)) return "anfrage"; if (l.length >= MAX_SAETZE || l.filter((y) => y.p === i && y.h === a.k).length >= MAX_JE) return "vielk"; l.push({ i: wort(8), p: i, h: a.k, x, t: Date.now() }); return "";
  }
  async satz(a) { const d = await this.dran(a, (w) => (!w.h.some((x) => x.k === a.k) ? "haus" : !glatt(a.x, 200) ? "leer" : "")); if (d.fehler) return d; const f = this.schreib(d.w, d.i, a); if (f && !d.neu) return { fehler: f }; const r = await this.fertig(d); return f ? { ...r, fehler: f } : r; }
  async satzweg(a) {                                                          // den eigenen, der Chef jeden
    const d = await this.dran(a, () => ""); if (d.fehler) return d; const x = (d.w.k || []).find((y) => y.i === a.i); if (!x) return this.zeig(d.w, d.i); if (x.p !== d.i && d.w.chef !== d.i) return { fehler: "darf" }; d.w.k = d.w.k.filter((y) => y !== x); return this.fertig(d);
  }

  // ---------------------------------------------------------------- wann haben alle Zeit? Der Chef legt den Zeitraum fest, jeder tippt seine Tage an ("0110...", ein Zeichen je Tag)
  kreuze(w, i, a) { if (!w.z || typeof a.d !== "string" || a.d.length !== w.z.n || !/^[01]+$/.test(a.d)) return false; if (a.d.includes("1")) w.p[i].d = a.d; else delete w.p[i].d; w.p[i].t = Date.now(); return true; }
  async tage(a) { const d = await this.dran(a, (w) => (!w.z ? "keinefrist" : typeof a.d !== "string" || a.d.length !== w.z.n || !/^[01]+$/.test(a.d) ? "anfrage" : "")); if (d.fehler) return d; this.kreuze(d.w, d.i, a); return this.fertig(d); }
  async frist(a) {
    const w = this.w(); if (!w) return { fehler: "weg" }; const i = "k" + a.ki; if (w.chef !== i) return { fehler: "darf" }; const n = Math.floor(Number(a.n)) || 0;
    if (!n) { delete w.z; for (const q of Object.values(w.p)) delete q.d; } else {
      if (!DATUM.test(a.von || "") || n < 1 || n > MAX_TAGE) return { fehler: "anfrage" }; const alt = w.z, ab = alt ? tagNr(a.von) - tagNr(alt.von) : 0; w.z = { von: a.von, n, nn: Math.max(0, Math.min(n - 1, Math.floor(Number(a.nn)) || 0)) };
      for (const q of Object.values(w.p)) if (q.d) { let m = ""; for (let j = 0; j < n; j++) m += q.d[j + ab] === "1" ? "1" : "0"; if (m.includes("1")) q.d = m; else delete q.d; }          // der Zeitraum wandert, die schon angetippten Tage bleiben
    } return this.fertig({ w, i, neu: 0 });
  }
  async figur(a) {                                                            // Gaeste waehlen selbst (g), bei Konten meldet es der Dienst (ki)
    const f = a.ki && Number.isInteger(a.f) ? a.f : figurNr(a.f), h = schluessel(a.g) ? await sha(a.g) : "", w = this.w(); if (!w) return { fehler: "weg" }; if (f < 0) return { fehler: "anfrage" }; const i = a.ki ? "k" + a.ki : h && Object.keys(w.p).find((x) => w.p[x].g === h); if (!i || !w.p[i]) return { fehler: "wer" }; if (w.p[i].f !== f) { w.p[i].f = f; await this.merke(w); } return this.zeig(w, i);
  }

  async haus(a) {
    const w = this.w(); if (!w) return { fehler: "weg" }; const o = haus(a.h), i = "k" + a.ki; if (!w.p[i]) return { fehler: "wer" }; if (!o) return { fehler: "haus" }; if (w.h.some((x) => x.k === o.k)) return { ...this.zeig(w, i), schon: 1 }; if (w.h.length >= MAX_HAEUSER) return { fehler: "vieleh" };
    w.h.push({ ...o, vi: i, vn: w.p[i].n, a: Date.now() }); if (!w.von && a.von) Object.assign(w, reisezeit(a)); await this.merke(w); return this.zeig(w, i);
  }
  async hausweg(a) {
    const w = this.w(); if (!w) return { fehler: "weg" }; const i = "k" + a.ki, x = w.h.find((y) => y.k === a.k); if (!w.p[i]) return { fehler: "wer" }; if (!x) return this.zeig(w, i); if (x.vi !== i && w.chef !== i) return { fehler: "darf" };
    w.h = w.h.filter((y) => y !== x); for (const q of Object.values(w.p)) delete q.s[x.k]; if (w.k) w.k = w.k.filter((y) => y.h !== x.k); await this.merke(w); return this.zeig(w, i);
  }
  async tauf(a) { const w = this.w(); if (!w) return { fehler: "weg" }; if (w.chef !== "k" + a.ki) return { fehler: "darf" }; const n = glatt(a.n, 40); if (!n) return { fehler: "nameform" }; w.n = n; if (a.von !== undefined) Object.assign(w, reisezeit(a)); await this.merke(w); return this.zeig(w, w.chef); }
  async person(a) {                                                           // der Chef nimmt jemanden heraus, zum Beispiel einen doppelten Gast
    const w = this.w(); if (!w) return { fehler: "weg" }; if (w.chef !== "k" + a.ki) return { fehler: "darf" }; if (a.i === w.chef || !w.p[a.i]) return this.zeig(w, w.chef); delete w.p[a.i]; if (w.k) w.k = w.k.filter((y) => y.p !== a.i); await this.merke(w); return this.zeig(w, w.chef);
  }
  async loeschen(a) { const w = this.w(); if (!w) return { ok: 1 }; if (w.chef !== "k" + a.ki) return { fehler: "darf" }; await this.leer(); return { ok: 1 }; }
  // ---------------------------------------------------------------- Runde zu zweit. Person 1 legt die Karten auf und weist sich mit einem eigenen Schluessel aus (g), Person 2 hat nur den Link
  async rundeNeu(a) {
    if (this.w()) return { fehler: "gibt" }; const g = b64(zufall(32)); await this.merke({ v: 0, t: Date.now(), runde: 1, ...(a.zu ? { zu: 1 } : {}), chef: "k" + a.ki, cn: a.kn, cf: a.kf, g: await sha(g), r: null }); return { c: a.c, g };
  }
  async runde(a) {                                                            // was: lies | karten | tipp | fort | gast. p = 1 oder 2. nr = um welche Runde es geht
    const h = schluessel(a.g) ? await sha(a.g) : "", w = this.w(); if (!w || !w.runde) return { fehler: "weg" };
    if (w.zu) { if (!a.ko || a.was === "gast") return { fehler: "darf" }; if (a.ko === 2 && w.zw !== a.ki) { if (w.zw) return { fehler: "weg" }; w.zw = a.ki; await this.merke(w); } }          // geschlossen: nur die zwei Konten der Zusatzseite, kein Link, kein Gast. Jedes sieht nur die eigenen Antworten und die Treffer
    if (a.was === "gast") return { ok: 1 }; const p = w.zu ? a.ko : a.p === 1 ? 1 : 2; if (!w.zu && p === 1 && h !== w.g) return { fehler: "darf" };
    this.da = this.da || {}; this.da[p] = Date.now(); const r = w.r;
    if (a.was === "karten") {
      if (p !== 1 && !w.zu) return { fehler: "darf" }; const k = []; for (const x of (Array.isArray(a.k) ? a.k : []).slice(0, MAX_KARTEN)) { const o = karte(x); if (o && !k.some((y) => y.i === o.i)) k.push(o); } if (k.length < 2) return { fehler: "anfrage" };
      w.r = { nr: (r ? r.nr : 0) + 1, t: glatt(a.t, 40), k, j: { 1: "-".repeat(k.length), 2: "-".repeat(k.length) } }; await this.merke(w);
    } else if (a.was === "tipp") {
      if (r && a.nr === r.nr && Number.isInteger(a.i) && a.i >= 0 && a.i < r.k.length) { const j = r.j[p], z = a.ja === 1 ? "1" : a.ja === 0 ? "0" : "-"; if (j[a.i] !== z) { r.j[p] = j.slice(0, a.i) + z + j.slice(a.i + 1); await this.merke(w); } }
    } else if (a.was === "fort") { if (p !== 1 && !w.zu) return { fehler: "darf" }; await this.leer(); return { ok: 1 }; } else if (a.was !== "lies") return { fehler: "anfrage" };
    const da = Date.now() - (this.da[3 - p] || 0) < 15000 ? 1 : 0; if (a.was === "lies" && a.v === w.v) return { v: w.v, gleich: 1, da }; const q = w.r, o = { v: w.v, da, cn: w.cn, ...(w.cf === undefined ? {} : { cf: w.cf }) }; if (!q) return o;
    const treffer = []; for (let i = 0; i < q.k.length; i++) if (q.j[1][i] === "1" && q.j[2][i] === "1") treffer.push(i);          // Was die andere Person sonst getippt hat, erfaehrt niemand, nur wie weit sie ist
    return { ...o, nr: q.nr, t: q.t, k: q.k, ich: q.j[p], weit: q.j[3 - p].replace(/-/g, "").length, treffer };
  }
  async raus(a) {                                                             // aussteigen. Geht der Chef, uebernimmt der naechste mit Konto, sonst ist Schluss
    const w = this.w(), i = "k" + a.ki; if (!w || !w.p[i]) return { ok: 1 }; delete w.p[i]; if (w.k) w.k = w.k.filter((y) => y.p !== i); if (w.chef === i) { const n = Object.keys(w.p).find((x) => x[0] === "k"); if (!n) { await this.leer(); return { ok: 1, fort: 1 }; } w.chef = n; w.cn = w.p[n].n; } await this.merke(w); return { ok: 1 };
  }
}

// ================================================================ Tuer: prueft jede Anfrage und reicht sie weiter
const STATUS = { raus: 401, falsch: 401, wer: 403, darf: 403, code: 403, zustellung: 502, weg: 404, name: 409, mail: 409, gibt: 409, gesperrt: 429, bremse: 429, voll: 429, viele: 429, vollfach: 413, fehlt: 404 };
const LEICHT = /^\{"tu":"(neue|wuensche|buero|bots|spiel|extra)"/;                    // reines Nachsehen hat eine weitere Bremse als Einloggen und Registrieren
const ORTE = { locationHint: "weur" };                                        // der Speicher soll in Westeuropa liegen, egal woher die erste Anfrage kommt
const konten = (env) => env.KONTEN.get(env.KONTEN.idFromName("alle"), ORTE), wahl = (env, c) => env.WAHLEN.get(env.WAHLEN.idFromName(c), ORTE);
let gutBis = 0;
export async function kontoGeht(env) { if (gutBis > Date.now()) return 2; try { const j = env.KONTEN && env.WAHLEN ? await konten(env).da() : 0; if (j === 2) gutBis = Date.now() + 600000; return j; } catch (e) { console.log("Konten:", String(e).slice(0, 120)); return 0; } }      // 0 geht nicht, 1 geht, 2 geht und der Chef steht fest

export async function konto(req, env, pfad, json, ctx, kopf) {
  const wer = req.headers.get("CF-Connecting-IP") || "unbekannt"; if (!env.KONTEN || !env.WAHLEN) return json(503, { fehler: "dienst" });
  let a; try {
    const roh = await req.text(), ko = pfad === "/konto", fach = ko && roh.startsWith('{"tu":"fach"'), leicht = ko && LEICHT.test(roh), bremse = !ko || leicht ? env.BREMSE_WAHL : fach ? env.BREMSE_FACH : env.BREMSE_KONTO; if (bremse && !(await bremse.limit({ key: wer })).success) return json(429, { fehler: "bremse" });
    if (roh.length > (fach ? MAX_ALLES * 1.4 : 24000)) return json(413, { fehler: "zulang" }); a = JSON.parse(roh); if (a && ko && (leicht && !LEICHT.test('{"tu":"' + a.tu + '"') || fach !== (a.tu === "fach"))) return json(400, { fehler: "anfrage" });          // was vorne steht, muss auch gelten: Sonst kaeme man an der engen Bremse vorbei
  } catch { return json(400, { fehler: "anfrage" }); }
  if (!a || typeof a !== "object" || Array.isArray(a) || typeof a.tu !== "string") return json(400, { fehler: "anfrage" }); for (const k of ["ki", "kn", "kf"]) delete a[k];                      // wer jemand ist, sagt nur der Speicher, nie die Anfrage
  try { const r = await (pfad === "/konto" ? kontoTu(env, a, ctx, kopf) : wahlTu(env, a, kopf)); if (r instanceof Response) return r; return json(r && r.fehler ? STATUS[r.fehler] || 400 : 200, r || { fehler: "anfrage" }); }
  catch (e) { console.log("Konto:", a.tu, String((e && e.message) || e).slice(0, 160)); return json(503, { fehler: "dienst" }); }
}
async function kontoTu(env, a, ctx, kopf) {
  const K = konten(env); if (a.tu === "neu") { const r = await K.neu(a); if (r.id) ctx.waitUntil(K.meldeNeu(r.id).catch((e) => console.log("Melden:", String(e).slice(0, 120)))); return r; } if (a.tu === "chef") return K.chef(a, String(env.CHEF || ""));
  if (a.tu === "wunsch") { const r = await K.wunsch(a); if (r.melde) ctx.waitUntil(K.meldeWunsch(r).catch((e) => console.log("Melden:", String(e).slice(0, 120)))); return r.fehler ? r : { ok: 1, noch: r.noch }; }
  if (a.tu === "ich" || a.tu === "neue") { const r = await K[a.tu](a); if (r.neuF) { delete r.neuF; for (const x of await K.wahlen(r.id)) try { await wahl(env, x.c).figur({ ki: r.id, f: r.f }); } catch (e) { console.log("Figur:", String(e).slice(0, 80)); } } return r; }
  if (["mit", "fach", "wuensche", "wunschtu", "buero", "bot", "botweg", "bots", "spiel", "melden", "salz", "rein", "not", "raus", "passwort", "neuerCode"].includes(a.tu)) return K[a.tu](a);
  if (a.tu === "extra") { const w = await K.wer(a.s); return !w ? { fehler: "raus" } : w.c || w.m ? extraPaket(false, a.v, kopf) : { fehler: "darf" }; }          // nur fuer das Chef-Konto und die zweite Person (extra.js)
  if (a.tu === "figur") { const r = await K.figur(a); if (r.ok) for (const x of r.l) try { await wahl(env, x.c).figur({ ki: r.id, f: r.f }); } catch (e) { console.log("Figur:", String(e).slice(0, 80)); } return r.ok ? { ok: 1, f: r.f } : r; }
  if (a.tu === "weg") { const r = await K.weg(a); if (r.ok) for (const x of r.l) { try { const q = await wahl(env, x.c).raus({ ki: r.id }); if (q.fort) await K.wahlFort(x.c); } catch (e) { console.log("Aussteigen:", String(e).slice(0, 80)); } } return r.ok ? { ok: 1 } : r; }
  return { fehler: "anfrage" };
}
async function rundeTu(env, a, kopf) {
  const W = (c) => env.WAHLEN.get(env.WAHLEN.idFromName("runde:" + c), ORTE);
  if (a.was === "neu") { const w = await konten(env).wer(a.s); if (!w) return { fehler: "raus" }; if (!(w.c || w.m) || !extraKopf()) return { fehler: "darf" }; const c = wort(12); return W(c).rundeNeu({ ki: w.id, kn: w.name, kf: w.f, c, zu: a.zu ? 1 : 0 }); }
  if (!CODE.test(a.c || "")) return { fehler: "weg" }; delete a.ko; delete a.ki; if (a.s) { const w = await konten(env).wer(a.s); if (!w) return { fehler: "raus" }; a.ko = w.c ? 1 : w.m ? 2 : 0; a.ki = w.id; }          // geschlossene Runde: Wer man ist, sagt allein das Konto
  const r = await W(a.c).runde(a); return a.was === "gast" && r.ok ? extraPaket(true, a.v, kopf) : r;
}
async function wahlTu(env, a, kopf) {
  if (a.tu === "runde") return rundeTu(env, a, kopf); if (a.tu !== "neu" && !CODE.test(a.c || "")) return { fehler: "weg" };
  if (a.tu === "gast") return wahl(env, a.c).gast(a);
  const K = konten(env), ich = a.s ? await K.wer(a.s) : null; if (a.s && !ich && a.tu !== "lies") return { fehler: "raus" }; if (ich) { a.ki = ich.id; a.kn = ich.name; a.kf = ich.f; }
  const fort = async (r) => { if (ich && r.fehler === "weg") await K.wahlWeg(ich.id, a.c); return r; };      // gibt es nicht mehr: auch aus der Liste des Kontos nehmen
  if (a.tu === "figur" && !ich) return wahl(env, a.c).figur(a);               // mit Konto geht das ueber /konto, dann gilt es ueberall
  if (["lies", "stern", "satz", "satzweg", "tage"].includes(a.tu)) { const r = await fort(await wahl(env, a.c)[a.tu](a)); if (r.neu && ich) await K.wahlDazu(ich.id, a.c, r.n, r.chef === "k" + ich.id); return r; }
  if (!ich) return { fehler: "raus" };                                        // ab hier nur eingeloggt
  if (a.tu === "neu") {
    if ((await K.wahlen(ich.id)).length >= MAX_WAHLEN) return { fehler: "vielew" }; const c = wort(12), r = await wahl(env, c).neu(a); if (r.fehler) return r; await K.wahlDazu(ich.id, c, r.n, true); return { ...r, c };
  }
  const W = wahl(env, a.c);
  if (a.tu === "dabei") { const r = await fort(await W.dabei(a)); if (!r.fehler && !(await K.wahlDazu(ich.id, a.c, r.n, r.chef === "k" + ich.id))) r.vielew = 1; return r; }
  if (["haus", "hausweg", "person", "frist"].includes(a.tu)) return fort(await W[a.tu](a));
  if (a.tu === "name") { const r = await W.tauf(a); if (!r.fehler) await K.wahlName(a.c, r.n); return r; }
  if (a.tu === "loeschen") { const r = await W.loeschen(a); if (!r.fehler) await K.wahlFort(a.c); return r; }
  if (a.tu === "raus") { const r = await W.raus(a); if (!r.fehler) { if (r.fort) await K.wahlFort(a.c); else await K.wahlWeg(ich.id, a.c); } return r; }
  return { fehler: "anfrage" };
}
