/* NecroBull als App: merkt sich den letzten Stand, damit die Seite auch ohne Internet aufgeht.
   Mit Internet kommt immer alles frisch, das Gemerkte ist nur die Reserve. Fremde Adressen (Bilder, Kurse, KI) gehen hier nicht durch. */
var FACH = "necrobull-1", MAX = 120, WARTEN = 7000, HIER = new URL("./", self.location).pathname, zuletzt = {};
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
  // Ganze Seite: Ist das Netz sehr langsam, kommt nach sieben Sekunden der gemerkte Stand. Die Zahlen holt sich die Seite danach selbst.
  e.respondWith(new Promise(function (ja, nein) {
    var fertig = false, uhr = setTimeout(function () { alt().then(function (a) { if (a && !fertig) { fertig = true; ja(a); } }); }, WARTEN);
    netz.then(function (a) { clearTimeout(uhr); if (!fertig) { fertig = true; ja(a); } }, function (f) { clearTimeout(uhr); alt().then(function (a) { if (fertig) return; fertig = true; if (a) ja(a); else nein(f); }); });
  }));
});
