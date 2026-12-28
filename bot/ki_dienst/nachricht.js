// NecroBull: Nachricht aufs Handy (Web Push). Gebraucht wird sie nur fuer den Chef der Seite, wenn sich jemand neu registriert (konto.js).
// Der Browser gibt beim Einschalten eine Adresse und zwei Schluessel her. Damit wird jede Nachricht so verschluesselt (RFC 8291, aes128gcm), dass Apple, Google und Mozilla sie nur weiterreichen, aber nicht lesen koennen.
// Der Dienst weist sich dort mit einem eigenen Schluessel aus (RFC 8292, VAPID). Der entsteht beim ersten Mal in konto.js und verlaesst den Dienst nie.
const enc = new TextEncoder(), SEITE = "https://onxy-devin.github.io/necrobull/", B64 = /^[A-Za-z0-9_-]+$/, P256 = { name: "ECDH", namedCurve: "P-256" }, ES256 = { name: "ECDSA", namedCurve: "P-256" };
const HAEUSER = /^(web\.push\.apple\.com|fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|[a-z0-9-]{1,40}\.notify\.windows\.com)$/;          // nur die echten Zusteller. So laesst sich der Dienst nicht zu fremden Adressen schicken

export const b64 = (b) => { let s = ""; for (const x of new Uint8Array(b)) s += String.fromCharCode(x); return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); };
export const von64 = (t) => Uint8Array.from(atob(t.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
const zusammen = (...l) => { const o = new Uint8Array(l.reduce((a, x) => a + x.length, 0)); let i = 0; for (const x of l) { o.set(x, i); i += x.length; } return o; };

export function abo(x) {                                                      // das Abo aus dem Browser: {endpoint, keys: {p256dh, auth}}. Alles andere wird abgelehnt
  if (!x || typeof x !== "object" || typeof x.endpoint !== "string" || x.endpoint.length > 900 || !x.keys || typeof x.keys !== "object") return null; const p = String(x.keys.p256dh || "").replace(/=+$/, ""), a = String(x.keys.auth || "").replace(/=+$/, "");
  let u; try { u = new URL(x.endpoint); } catch { return null; } if (u.protocol !== "https:" || !HAEUSER.test(u.hostname) || u.port || u.username || u.password) return null;
  return p.length === 87 && p[0] === "B" && B64.test(p) && a.length === 22 && B64.test(a) ? { ende: u.href, p, a } : null;
}
export async function ausweisNeu() {                                          // eigenes Schluesselpaar. o darf jeder sehen, g bleibt im Dienst
  const k = await crypto.subtle.generateKey(ES256, true, ["sign", "verify"]); return { o: b64(await crypto.subtle.exportKey("raw", k.publicKey)), g: await crypto.subtle.exportKey("jwk", k.privateKey) };
}
export async function ausweis(ende, paar, jetzt = Date.now()) {               // Kopfzeile "Authorization" fuer einen Zusteller, zwoelf Stunden gueltig
  const teil = (o) => b64(enc.encode(JSON.stringify(o))), t = teil({ typ: "JWT", alg: "ES256" }) + "." + teil({ aud: new URL(ende).origin, exp: Math.floor(jetzt / 1000) + 43200, sub: SEITE });
  const k = await crypto.subtle.importKey("jwk", paar.g, ES256, false, ["sign"]), s = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, k, enc.encode(t)); return "vapid t=" + t + "." + b64(s) + ", k=" + paar.o;
}
async function ziehe(salz, stoff, info, n) { const k = await crypto.subtle.importKey("raw", stoff, "HKDF", false, ["deriveBits"]); return new Uint8Array(await crypto.subtle.deriveBits({ name: "HKDF", hash: "SHA-256", salt: salz, info }, k, n * 8)); }
export async function verschluessele(text, p, a, fest) {                      // fest = {paar, salz} nur fuer die Pruefung mit dem Beispiel aus RFC 8291
  const paar = fest ? fest.paar : await crypto.subtle.generateKey(P256, true, ["deriveBits"]), salz = fest ? fest.salz : crypto.getRandomValues(new Uint8Array(16)), ihr = von64(p), wir = new Uint8Array(await crypto.subtle.exportKey("raw", paar.publicKey));
  const gemeinsam = new Uint8Array(await crypto.subtle.deriveBits({ name: "ECDH", public: await crypto.subtle.importKey("raw", ihr, P256, false, []) }, paar.privateKey, 256));
  const stoff = await ziehe(von64(a), gemeinsam, zusammen(enc.encode("WebPush: info\0"), ihr, wir), 32), k = await ziehe(salz, stoff, enc.encode("Content-Encoding: aes128gcm\0"), 16), n = await ziehe(salz, stoff, enc.encode("Content-Encoding: nonce\0"), 12);
  const zu = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv: n }, await crypto.subtle.importKey("raw", k, "AES-GCM", false, ["encrypt"]), zusammen(enc.encode(text), new Uint8Array([2]))));
  return zusammen(salz, new Uint8Array([0, 0, 16, 0, wir.length]), wir, zu);          // Kopf: Salz, Blockgroesse 4096, unser Schluessel. Danach der Text
}
export async function sende(x, daten, paar) {                                 // "ok", "fort" (dieses Geraet gibt es nicht mehr) oder "fehler"
  for (let v = 0; v < 2; v++) {
    try {
      const r = await fetch(x.ende, { method: "POST", redirect: "manual", signal: AbortSignal.timeout(10000), headers: { Authorization: await ausweis(x.ende, paar), "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", TTL: "259200", Urgency: "high" }, body: await verschluessele(JSON.stringify(daten), x.p, x.a) });
      if (r.ok) return "ok"; if (r.status === 404 || r.status === 410) return "fort"; console.log("Nachricht:", new URL(x.ende).hostname, r.status, (await r.text()).slice(0, 120)); if (r.status < 500 && r.status !== 429) return "fehler";
    } catch (e) { console.log("Nachricht:", String((e && e.message) || e).slice(0, 120)); }
    if (!v) await new Promise((ja) => setTimeout(ja, 2500));
  }
  return "fehler";
}
