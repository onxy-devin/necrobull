/* NecroBull: Zusatzseite des Chef-Kontos. Hier steht nur, wie sie geladen wird. Ihr Inhalt kommt vom Dienst, und nur wenn das Chef-Konto oder die eine Person eingeloggt ist, die es eingeladen hat (bot/ki_dienst/extra.js).
   Mit einem Code hinter dem # ist es der Link zu einer Runde zu zweit: Dafuer gibt es ein kleines Paket, das geht ohne Konto.
   Das Paket bleibt auf dem Geraet liegen, dann geht die Seite sofort auf, auch ohne Netz. Beim Ausloggen verschwindet es (konto.js). */
(function () {
  "use strict";
  var el = document.getElementById("extra"), K = window.NBKonto, code = (/^#([a-z2-9]{12})$/.exec(location.hash) || [])[1] || "", art = code ? "gast" : "haupt", laeuft = false, wer = "", seit = Date.now(), hand = false; ["pointerdown", "keydown", "wheel", "touchstart"].forEach(function (n) { addEventListener(n, function () { hand = true; }, { passive: true, capture: true }); });
  function sag(titel, satz, knopf) { el.innerHTML = '<div class="x-leer"><h1>' + titel + "</h1>" + (satz ? "<p>" + satz + "</p>" : "") + (knopf || '<a href="./">Zur Startseite</a>') + "</div>"; document.body.classList.add("bereit"); }
  function lager(tu) { if (!window.caches) return Promise.resolve(null); return caches.open("nb-extra").then(tu).catch(function () { return null; }); }
  function hole() { return lager(function (c) { return c.match("extra-" + art).then(function (r) { return r && r.text().then(function (t) { return { v: r.headers.get("X-Fassung"), t: t }; }); }); }); }
  function lege(p) { return lager(function (c) { return c.put("extra-" + art, new Response(p.t, { headers: { "Content-Type": "text/javascript; charset=utf-8", "X-Fassung": p.v } })); }); }
  function zeige(p) {
    if (laeuft) return; laeuft = true; el.innerHTML = ""; var s = document.createElement("script"); s.textContent = p.t; document.body.appendChild(s);
    try { window.NBExtra(el, { code: code, v: p.v }); document.body.classList.add("bereit"); } catch (e) { if (window.console) console.error(e); laeuft = false; lager(function (c) { return c.delete("extra-" + art); }); sag("Das hat nicht geklappt", "Lade die Seite neu.", '<button type="button" onclick="location.reload()">Neu laden</button>'); }
  }
  function los() {
    if (laeuft || !code && !K.extra()) return; wer = (K.ich() || {}).id; el.innerHTML = '<div class="x-leer x-lade"><p>Einen Moment.</p></div>';
    hole().then(function (alt) {
      if (alt && alt.t) zeige(alt);                                                       // sofort das Gemerkte. Gibt es eine neue Fassung und hat noch niemand etwas angefasst, geht sie gleich danach auf, sonst beim naechsten Oeffnen
      return K.paket(code, alt ? alt.v : "").then(function (r) {
        if (r.t) return lege(r).then(function () { if (laeuft && !hand && Date.now() - seit < 12000) location.reload(); else zeige(r); }); if (r.gleich) return; if (r.fehler === "darf" || r.fehler === "raus" || r.fehler === "weg") lager(function (c) { return c.delete("extra-" + art); }); if (laeuft && r.fehler !== "weg") return; laeuft = false;
        if (r.fehler === "weg") sag("Diese Runde gibt es nicht mehr", "Lass dir einen neuen Link schicken."); else if (r.fehler === "fehlt") sag("Diese Seite ist noch nicht eingerichtet", "Mach auf deinem Mac einen Doppelklick auf „NecroBull hochladen“."); else if (r.fehler === "darf") nichts(); else sag("Keine Verbindung", K.sagt(r), '<button type="button" onclick="location.reload()">Noch einmal</button>');
      });
    });
  }
  function nichts() { sag("Diese Seite gibt es für dein Konto nicht", ""); }
  if (code) { document.body.classList.add("x-gast"); los(); return; }
  addEventListener("nbkonto", function () { if (laeuft && (K.ich() || {}).id !== wer) location.reload(); else if (!laeuft) (K.extra() ? los : K.ich() ? nichts : function () { })(); });          // gerade eingeloggt, ausgeloggt, oder das Konto darf jetzt herein
  addEventListener("hashchange", function () { if (/^#[a-z2-9]{12}$/.test(location.hash) && !document.querySelector("[data-tab]")) location.reload(); });
  if (K.extra()) los(); else if (K.ich()) K.frisch().then(function () { if (!K.extra()) nichts(); });
  else if (!K.an()) sag("Gerade geht das Einloggen nicht", "Versuch es in ein paar Minuten noch einmal.");
})();
