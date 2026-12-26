/* NecroBull als App: eigenes Symbol auf dem Homescreen oder im Dock, ganzer Bildschirm, letzter Stand auch ohne Internet (sw.js).
   Laeuft vor den anderen Programmen, damit mitgebrachte Listen schon da sind, wenn die Seite sie liest. */
(function () {
  "use strict";
  var D_ = document, W = window, ua = navigator.userAgent, web = /^https?:$/.test(location.protocol), basis = location.pathname.replace(/[^\/]*$/, ""), LISTEN = ["nb_aktien", "nb_reisen"], ruf = null;
  var app = navigator.standalone === true || !!(W.matchMedia && (matchMedia("(display-mode:standalone)").matches || matchMedia("(display-mode:fullscreen)").matches)), ipad = /iPad/.test(ua) || /Macintosh/.test(ua) && navigator.maxTouchPoints > 1, ios = /iPhone|iPod/.test(ua) || ipad, android = /Android/.test(ua), mac = /Macintosh/.test(ua) && !ipad, chrom = /Chrome|CriOS|Edg/.test(ua), firefox = /Firefox|FxiOS/.test(ua);
  var SEITE = /aktien\.html/.test(location.pathname) || D_.body && D_.body.classList.contains("firma") && !D_.body.classList.contains("reise") ? "aktien" : D_.body && D_.body.classList.contains("reise") ? "reisen" : "btc", NAME = { btc: "NecroBull", aktien: "NB Aktien", reisen: "NB Reisen" }[SEITE];

  // ------------------------------------------------------------ Listen mitnehmen: Die App auf dem iPhone hat einen eigenen Speicher, nur Cookies kommen beim Hinzufuegen mit.
  function weg(k) { D_.cookie = k + "=;path=" + basis + ";max-age=0"; }
  function mitgeben() { LISTEN.forEach(function (k) { try { var t = localStorage.getItem(k); if (!t) return; if (k === "nb_reisen") { var j = JSON.parse(t); delete j.letzte; t = JSON.stringify(j); } t = encodeURIComponent(t); if (t.length < 3600) D_.cookie = k + "=" + t + ";path=" + basis + ";max-age=900;samesite=strict" + (location.protocol === "https:" ? ";secure" : ""); } catch (e) { } }); }
  function auspacken() { LISTEN.forEach(function (k) { try { var m = new RegExp("(?:^|; )" + k + "=([^;]+)").exec(D_.cookie); if (m && !localStorage.getItem(k)) { var t = decodeURIComponent(m[1]); JSON.parse(t); localStorage.setItem(k, t); } if (m) weg(k); } catch (e) { } }); }
  if (app) { D_.documentElement.classList.add("alsapp"); auspacken(); }

  if (web && "serviceWorker" in navigator && !W.NB_OHNE_SW) addEventListener("load", function () { navigator.serviceWorker.register("sw.js").catch(function () { }); });
  addEventListener("beforeinstallprompt", function (e) { e.preventDefault(); ruf = e; });
  addEventListener("appinstalled", function () { ruf = null; zu(); var c = D_.getElementById("appchip"); if (c) c.remove(); });

  // ------------------------------------------------------------ Anleitung, passend zum Geraet
  var TEILEN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15.500V3M7.500 7 12 2.500 16.500 7M8 10.500H5.500V21h13V10.500H16"/></svg>', PLUS = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="4"/><path d="M12 8.500v7M8.500 12h7"/></svg>', PUNKTE = '<svg viewBox="0 0 24 24" class="voll" aria-hidden="true"><circle cx="5" cy="12" r="2.200"/><circle cx="12" cy="12" r="2.200"/><circle cx="19" cy="12" r="2.200"/></svg>', HAKEN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.500 10 17.500 19.500 7"/></svg>', LEISTE = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4.500" width="18" height="15" rx="2.500"/><path d="M3 9h18"/></svg>', KREUZ = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 3 17 17M17 3 3 17"/></svg>';
  function schritte() {
    if (ios) return [[TEILEN, "Tippe auf <b>Teilen</b>. Siehst du das Zeichen nicht, tippe zuerst auf die drei Punkte."], [PLUS, "Wisch etwas nach unten und tippe auf <b>Zum Home-Bildschirm</b>."], [HAKEN, "Tippe oben auf <b>Hinzufügen</b>. Lass „Als Web-App öffnen“ an."]];
    if (mac && !chrom && !firefox) return [[LEISTE, "Klick oben in der Menüleiste auf <b>Ablage</b>."], [PLUS, "Wähl <b>Zum Dock hinzufügen</b>."], [HAKEN, "Klick auf <b>Hinzufügen</b>. Das Symbol liegt dann unten im Dock."]];
    if (android) return [[PUNKTE, "Öffne oben rechts das Menü mit den drei Punkten."], [PLUS, "Tippe auf <b>App installieren</b> oder <b>Zum Startbildschirm hinzufügen</b>."], [HAKEN, "Bestätige mit <b>Installieren</b>."]];
    if (chrom) return [[PUNKTE, "Öffne oben rechts das Menü mit den drei Punkten."], [PLUS, "Wähl <b>Streamen, speichern und teilen</b> und dann <b>Seite als App installieren</b>."], [HAKEN, "Klick auf <b>Installieren</b>."]];
    return [[LEISTE, "Dieser Browser kann keine Web-Apps ablegen. Öffne die Seite auf dem iPhone oder iPad in Safari, auf dem Mac in Safari oder Chrome."]];
  }
  var vorher = null;
  function zu() { var h = D_.getElementById("apphilfe"); if (!h) return; h.remove(); if (vorher && vorher.focus) vorher.focus({ preventScroll: true }); }
  function auf() {
    if (ruf) { var r = ruf; ruf = null; r.prompt(); return; } mitgeben(); zu(); vorher = D_.activeElement; var l = false; try { l = LISTEN.some(function (k) { return localStorage.getItem(k); }); } catch (e) { }
    var h = D_.createElement("div"); h.id = "apphilfe"; h.setAttribute("role", "dialog"); h.setAttribute("aria-modal", "true"); h.setAttribute("aria-labelledby", "apptitel");
    h.innerHTML = '<div class="karte"><button type="button" class="zumachen" aria-label="Schließen">' + KREUZ + '</button><img src="app/' + SEITE + '-180.png" width="72" height="72" alt=""><h2 id="apptitel" tabindex="-1">' + NAME + " als App</h2><p>Eigenes Symbol, ganzer Bildschirm, und der letzte Stand ist auch ohne Internet da.</p><ol>" + schritte().map(function (s) { return "<li><i>" + s[0] + "</i><span>" + s[1] + "</span></li>"; }).join("") + "</ol>" + (ios && l ? '<p class="klein">Deine Watchlist und deine Merkliste kommen mit. Dafür legt die Seite sie für 15 Minuten in ein Cookie.</p>' : "") + "</div>";
    h.addEventListener("click", function (e) { if (e.target === h || e.target.closest && e.target.closest(".zumachen")) zu(); }); D_.body.appendChild(h); D_.getElementById("apptitel").focus({ preventScroll: true });
  }
  addEventListener("keydown", function (e) { if (e.key === "Escape" && D_.getElementById("apphilfe")) { e.stopImmediatePropagation(); zu(); } }, true);
  D_.addEventListener("click", function (e) { var z = e.target.closest ? e.target : e.target.parentNode; if (z && z.closest && z.closest("[data-app]")) { e.preventDefault(); if (z.closest("[data-app]").getAttribute("data-app") === "weg") { try { localStorage.setItem("nb_app", "weg"); } catch (x) { } var c = D_.getElementById("appchip"); if (c) c.remove(); } else auf(); } });

  // Auf Handy und iPad steht unten auf der Startansicht ein kleiner Hinweis, bis man ihn wegtippt oder die App hat
  addEventListener("DOMContentLoaded", function () {
    var ja = web && !app && (ios || android) && D_.getElementById("start"), w = null; try { w = localStorage.getItem("nb_app"); } catch (e) { } if (!ja || w === "weg") return;
    var c = D_.createElement("div"); c.id = "appchip"; c.innerHTML = '<img src="app/' + SEITE + '-180.png" width="48" height="48" alt="" loading="lazy"><p><b>' + NAME + " als App</b><span>Mit eigenem Symbol auf dem Homescreen</span></p><button type='button' data-app='auf'>Zeigen</button><button type='button' class='zumachen' data-app='weg' aria-label='Hinweis ausblenden'>" + KREUZ + "</button>"; D_.getElementById("start").appendChild(c);
  });
  W.NBAPP = { auf: auf, zu: zu, app: app, info: function () { return app || !web ? "" : "<section><h3>Als App</h3><p style='margin-top:8px'>Du kannst die Seite wie eine App auf den Homescreen oder ins Dock legen. Sie öffnet sich dann ohne Browserleiste und zeigt den letzten Stand auch ohne Internet.</p><button type='button' class='mehrzeigen' data-app='auf'>So geht es</button></section>"; } };
})();
