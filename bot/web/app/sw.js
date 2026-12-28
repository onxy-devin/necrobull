/* NecroBull als App: merkt sich den letzten Stand, damit die Seite auch ohne Internet aufgeht.
   Mit Internet kommt immer alles frisch, das Gemerkte ist nur die Reserve. Fremde Adressen (Bilder, Kurse, KI) gehen hier nicht durch. */
var FACH = "necrobull-3", MAX = 120, WARTEN = 3500, NOTFALL = 20000, HIER = new URL("./", self.location).pathname, zuletzt = {};
self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (e) {
  e.waitUntil(caches.keys().then(function (k) { return Promise.all(k.filter(function (x) { return x.indexOf("necrobull-") === 0 && x !== FACH; }).map(function (x) { return caches.delete(x); })); }).then(function () { return self.clients.claim(); }));
});
function schluessel(u) { return u.origin + (u.pathname === HIER ? HIER + "index.html" : u.pathname); }          // ohne "?t=..." am Ende
function merke(k, r) {                                                                  // hoechstens alle zehn Minuten neu ablegen, das schont Akku und Speicher
  if (!r || r.status !== 200 || r.type !== "basic" || zuletzt[k] && Date.now() - zuletzt[k] < 600000) return; zuletzt[k] = Date.now(); var c = r.clone();
  return caches.open(FACH).then(function (f) { return f.put(k, c).then(function () { return f.keys(); }).then(function (l) { return l.length > MAX ? Promise.all(l.slice(0, l.length - MAX).map(function (x) { return f.delete(x); })) : null; }); }).catch(function () { delete zuletzt[k]; });
}
self.addEventListener("fetch", function (e) {
  var r = e.request, u = new URL(r.url); if (r.method !== "GET" || u.origin !== self.location.origin || u.pathname.indexOf(HIER) !== 0 || r.headers.has("range") || /\/sw\.js$/.test(u.pathname)) return;
  var k = schluessel(u), alt = function () { return caches.open(FACH).then(function (f) { return f.match(k); }); };
  var netz = fetch(r).then(function (a) { var m = merke(k, a); if (m && e.waitUntil) try { e.waitUntil(m); } catch (x) { } return a; });
  if (r.mode !== "navigate") { e.respondWith(netz.catch(function (f) { return alt().then(function (a) { if (a) return a; throw f; }); })); return; }
  // Ganze Seite: Ist das Netz langsam, kommt nach 3,5 Sekunden der gemerkte Stand. Die Zahlen holt sich die Seite danach selbst.
  // Gibt es weder Netz noch einen gemerkten Stand, kommt eine kleine Seite mit einem Knopf, nie eine leere Flaeche.
  e.respondWith(new Promise(function (ja) {
    var fertig = false, gib = function (a) { if (fertig || !a) return false; fertig = true; clearTimeout(uhr); clearTimeout(ende); ja(sauber(a)); return true; }, still = function () { return alt().catch(function () { return null; }); };
    var uhr = setTimeout(function () { still().then(gib); }, WARTEN), ende = setTimeout(function () { gib(leer()); }, NOTFALL);
    netz.then(function (a) { if (a.status < 500) return gib(a); return still().then(function (b) { gib(b || a); }); }, function () { return still().then(function (a) { gib(a || leer()); }); });
  }));
});
// Nachricht aufs Handy: Sie kommt verschluesselt vom eigenen Dienst (bot/ki_dienst/nachricht.js) und nur zum Chef der Seite, wenn sich jemand neu registriert hat oder einen Wunsch schickt (konto.js). Angezeigt wird immer etwas, sonst schaltet das iPhone sie ab.
self.addEventListener("push", function (e) {
  var d = {}; try { d = e.data.json() || {}; } catch (x) { } var l = [self.registration.showNotification(String(d.t || "NecroBull"), { body: String(d.x || "Schau in die Liste der neuen Leute."), icon: "app/btc-192.png", badge: "app/btc-192.png", lang: "de", data: { zu: d.zu === "wuensche" ? "wuensche" : "neue" } })];
  if (d.n > 0 && self.navigator.setAppBadge) l.push(self.navigator.setAppBadge(d.n).catch(function () { })); e.waitUntil(Promise.all(l));
});
self.addEventListener("notificationclick", function (e) {                                // angetippt: die offene Seite zeigt die Liste, sonst geht die Startseite damit auf
  var zu = e.notification.data && e.notification.data.zu || "neue"; e.notification.close(); e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (l) { var c = l.filter(function (x) { return x.url.indexOf(self.registration.scope) === 0; })[0]; if (!c) return self.clients.openWindow(self.registration.scope + "#" + zu); c.postMessage({ nb: zu }); return c.focus ? c.focus() : null; }));
});
function sauber(a) { return a.redirected ? new Response(a.body, { status: a.status, headers: a.headers }) : a; }   // Safari lehnt umgeleitete Antworten beim Start ab
function leer() { return new Response('<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NecroBull</title><body style="margin:0;min-height:100vh;display:grid;place-items:center;background:#0a0f28;color:#eef2ff;font:17px/1.5 system-ui,sans-serif"><div style="padding:24px;max-width:380px"><h1 style="font-size:26px;margin:0 0 8px">Keine Verbindung</h1><p>Prüf, ob dein Handy Internet hat, und versuch es dann noch einmal.</p><button onclick="location.reload()" style="width:100%;height:52px;border:0;border-radius:14px;background:#ffc531;color:#1a1303;font-size:17px;font-weight:700">Noch einmal</button></div>', { status: 503, headers: { "Content-Type": "text/html; charset=utf-8" } }); }
