/* NecroBull als App: eigenes Symbol auf dem Homescreen oder im Dock, ganzer Bildschirm, letzter Stand auch ohne Internet (sw.js).
   Laeuft vor den anderen Programmen, damit mitgebrachte Listen schon da sind, wenn die Seite sie liest. */
(function () {
  "use strict";
  var D_ = document, W = window, ua = navigator.userAgent, web = /^https?:$/.test(location.protocol), basis = location.pathname.replace(/[^\/]*$/, ""), LISTEN = ["nb_hell", "nb_aktien", "nb_reisen", "nb_kasse"], ruf = null;
  try { localStorage.removeItem("nb_urlaub"); localStorage.removeItem("nb_wetter"); } catch (e) { }          // Reste vom Countdown und vom Wetter aus der Zeit davor
  var app = navigator.standalone === true || !!(W.matchMedia && (matchMedia("(display-mode:standalone)").matches || matchMedia("(display-mode:fullscreen)").matches)), ipad = /iPad/.test(ua) || /Macintosh/.test(ua) && navigator.maxTouchPoints > 1, ios = /iPhone|iPod/.test(ua) || ipad, android = /Android/.test(ua), mac = /Macintosh/.test(ua) && !ipad, chrom = /Chrome|CriOS|Edg/.test(ua), firefox = /Firefox|FxiOS/.test(ua), drin = android && (/; wv\)|FBA[NV]|FB_IAB|Instagram|Snapchat|TikTok|musical_ly|Line\//.test(ua));          // drin: im eingebauten Browser einer anderen App, dort kann man nichts installieren
  var SEITE = /aktien\.html/.test(location.pathname) || D_.body && D_.body.classList.contains("firma") && !D_.body.classList.contains("reise") ? "aktien" : D_.body && D_.body.classList.contains("reise") ? "reisen" : "btc", NAME = { btc: "NecroBull", aktien: "NB Aktien", reisen: "NB Reisen" }[SEITE];

  if (app) { D_.documentElement.classList.add("alsapp"); auspacken(); }

  // ------------------------------------------------------------ Hell und Dunkel: Die Wahl gilt fuer alle Seiten. Ohne Wahl bleibt es dunkel, "auto" richtet sich nach dem Geraet.
  var MODI = [["dunkel", "Dunkel"], ["hell", "Hell"], ["auto", "Automatisch"]], modus = "dunkel", geraet = W.matchMedia && matchMedia("(prefers-color-scheme:light)"); try { modus = localStorage.getItem("nb_hell") || W.NB_MODUS || "dunkel"; } catch (e) { }
  W.NB_HELL = modus === "hell" || modus === "auto" && !!geraet && geraet.matches;
  if (W.NB_HELL) { D_.documentElement.classList.add("hell"); var tc = D_.querySelector("meta[name=theme-color]"); if (tc) tc.content = "#dfe9f8"; }
  // Wechselt das Geraet, laedt die Seite neu. Erst nach kurzer Pause und nur im Vordergrund: Das iPhone probiert beim Schliessen beide Farben kurz aus.
  if (modus === "auto" && geraet && geraet.addEventListener) (function () { var schau = function () { setTimeout(function () { if (!D_.hidden && geraet.matches !== W.NB_HELL) location.reload(); }, 900); }; geraet.addEventListener("change", schau); D_.addEventListener("visibilitychange", schau); })();
  function setzModus(m) { if (m === modus) return; try { localStorage.setItem("nb_hell", m); } catch (e) { return; } location.reload(); }                                  // neu laden: Die 3D-Gebaeude malen sich fuer Tag oder Nacht
  function modusHtml() { return '<div class="moduswahl"><b>Aussehen</b><div class="wahl" role="group" aria-label="Aussehen">' + MODI.map(function (m) { return '<button type="button" data-modus="' + m[0] + '" aria-pressed="' + (m[0] === modus) + '">' + m[1] + "</button>"; }).join("") + "</div></div>"; }
  D_.addEventListener("click", function (e) { var k = e.target.closest && e.target.closest("[data-modus]"); if (k) { e.preventDefault(); e.stopPropagation(); setzModus(k.getAttribute("data-modus")); } }, true);
  addEventListener("DOMContentLoaded", function () {
    var k = D_.getElementById("kopf"), s = D_.getElementById("start"), fu = D_.getElementById("fuss"); if (fu) fu.insertAdjacentHTML("afterbegin", modusHtml() + (web && !app && (ios || android) ? "<p class='applink'><button type='button' class='alslink' data-app='auf'>NecroBull als App ablegen</button></p>" : web && !app && !D_.getElementById("holen") ? "<p class='applink'><a class='alslink' href='app.html'>NecroBull aufs Handy holen</a></p>" : "")); if (k) { var b = D_.createElement("button"); b.id = "modus"; b.type = "button"; b.setAttribute("data-modus", W.NB_HELL ? "dunkel" : "hell"); b.title = W.NB_HELL ? "Dunkel anzeigen" : "Hell anzeigen"; b.setAttribute("aria-label", b.title);
      b.innerHTML = W.NB_HELL ? '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.500A8.500 8.500 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500z"/></svg>' : '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.300"/><path d="M12 2.500v2M12 19.500v2M2.500 12h2M19.500 12h2M5.300 5.300l1.400 1.400M17.300 17.300l1.400 1.400M18.700 5.300l-1.400 1.400M6.700 17.300l-1.400 1.400"/></svg>'; k.appendChild(b); }
    if (s && innerWidth < 1000) s.insertAdjacentHTML("beforeend", modusHtml());
  });

  // ------------------------------------------------------------ Listen mitnehmen: Die App auf dem iPhone hat einen eigenen Speicher, nur Cookies kommen beim Hinzufuegen mit.
  function weg(k) { D_.cookie = k + "=;path=" + basis + ";max-age=0"; }
  function mitgeben() { var platz = 5600; LISTEN.forEach(function (k) { try { var t = localStorage.getItem(k); if (!t) return; if (k === "nb_reisen") { var j = JSON.parse(t); delete j.letzte; t = JSON.stringify(j); } t = encodeURIComponent(t); if (t.length > Math.min(3600, platz)) return; platz -= t.length; D_.cookie = k + "=" + t + ";path=" + basis + ";max-age=900;samesite=strict" + (location.protocol === "https:" ? ";secure" : ""); } catch (e) { } }); }
  function auspacken() { LISTEN.forEach(function (k) { try { var m = new RegExp("(?:^|; )" + k + "=([^;]+)").exec(D_.cookie); if (m && !localStorage.getItem(k) && (k === "nb_hell" || localStorage.getItem("nb_besitzer") === null)) { var t = decodeURIComponent(m[1]); if (k !== "nb_hell") JSON.parse(t); localStorage.setItem(k, t); } if (m) weg(k); } catch (e) { } }); }

  // ------------------------------------------------------------ Start absichern: Das iPhone beendet Seiten, die zu viel Speicher brauchen, und zeigt dann nur eine leere Flaeche.
  // Deshalb merkt sich die Seite jeden Start. Kommt sie zweimal nicht durch, oeffnet sie ohne das 3D-Gebaeude. Haengt etwas, erscheint ein Hinweis mit zwei Knoepfen statt einer leeren Seite.
  var PROBE = "nb_start", FLACH = "nb_flach", pannen = [], daWar = false;
  function lies(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function setz(k, v) { try { if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { } }
  addEventListener("error", function (e) { if (e.message && pannen.length < 3) pannen.push(String(e.message).slice(0, 120) + (e.lineno ? " (" + e.lineno + ")" : "")); });
  addEventListener("unhandledrejection", function (e) { if (pannen.length < 3) pannen.push(String(e.reason && e.reason.message || e.reason).slice(0, 120)); });
  (function () {
    var p = (lies(PROBE) || "").split(","), n = +p[0] || 0, t = +p[1] || 0; if (Date.now() - t > 180000) n = 0;
    if (n >= 2) setz(FLACH, "auto"); if (lies(FLACH)) { W.NB_OHNE3D = true; D_.documentElement.classList.add("flach"); }
    setz(PROBE, (n + 1) + "," + Date.now());
    addEventListener("pagehide", function () { setz(PROBE, null); });
  })();
  function steht() { var k = D_.body && D_.body.classList; return !!k && (k.contains("bereit") || k.contains("ohne3d")); }
  function frisch(flach) {                                                               // alles Gemerkte weg und neu laden, die Listen bleiben
    if (flach) setz(FLACH, "hand"); setz(PROBE, null); var los = function () { location.replace(location.pathname + "?neu=" + Date.now() + location.hash); }, w = [];
    try { if (W.caches) w.push(caches.keys().then(function (l) { return Promise.all(l.map(function (x) { return caches.delete(x); })); })); if (navigator.serviceWorker) w.push(navigator.serviceWorker.getRegistrations().then(function (l) { return Promise.all(l.map(function (x) { return x.unregister(); })); })); } catch (e) { }
    setTimeout(los, 2500); Promise.all(w).then(los, los);
  }
  function hilfe() {
    if (daWar || steht() || D_.hidden) return; daWar = true; var h = D_.createElement("div"); h.id = "startnot"; h.setAttribute("role", "alert");
    h.innerHTML = "<div><h2>Die Seite hängt beim Öffnen</h2><p>Tippe zuerst auf „Neu laden“. Hilft das nicht, öffne sie ohne 3D-Gebäude.</p><button type='button' data-start='neu'>Neu laden</button><button type='button' data-start='flach'>Ohne 3D öffnen</button><p class='klein'></p></div>";
    h.querySelector(".klein").textContent = (pannen.length ? "Fehler: " + pannen.join(" | ") + ". " : "") + (/OS (\d+[_\d]*)/.exec(ua) ? "iOS " + RegExp.$1.replace(/_/g, ".") : ""); (D_.body || D_.documentElement).appendChild(h);
  }
  D_.addEventListener("click", function (e) { var k = e.target.closest && e.target.closest("[data-start]"); if (!k) return; var a = k.getAttribute("data-start"); if (a === "3d") { setz(FLACH, null); setz(PROBE, null); location.reload(); } else frisch(a === "flach"); });
  setTimeout(hilfe, 12000); D_.addEventListener("visibilitychange", function () { if (!D_.hidden) setTimeout(hilfe, 8000); });
  var pruef = setInterval(function () { if (!steht()) return; clearInterval(pruef); setTimeout(function () { setz(PROBE, null); }, 6000); var h = D_.getElementById("startnot"); if (h) h.remove(); }, 400);
  // Nimmt das iPhone der Seite die Grafik weg, waehrend die App im Hintergrund liegt, kommt sie meist wieder. Wenn nicht, einmal neu laden.
  addEventListener("webglcontextlost", function (e) { e.preventDefault(); var c = e.target, weg = true; c.addEventListener("webglcontextrestored", function () { weg = false; }, { once: true }); var warte = function () { if (!weg) return; if (D_.hidden) { setTimeout(warte, 1500); return; } var l = +lies("nb_grafik") || 0; setz("nb_grafik", String(Date.now())); if (Date.now() - l < 60000) setz(FLACH, "auto"); setz(PROBE, null); location.reload(); }; setTimeout(warte, 3500); }, true);

  if (web && "serviceWorker" in navigator && !W.NB_OHNE_SW) addEventListener("load", function () { navigator.serviceWorker.register("sw.js").catch(function () { }); });
  addEventListener("beforeinstallprompt", function (e) { e.preventDefault(); ruf = e; try { dispatchEvent(new Event("nbruf")); } catch (x) { } });
  addEventListener("appinstalled", function () { ruf = null; zu(); var c = D_.getElementById("appchip"); if (c) c.remove(); });

  // ------------------------------------------------------------ Anleitung, passend zum Geraet
  var TEILEN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15.500V3M7.500 7 12 2.500 16.500 7M8 10.500H5.500V21h13V10.500H16"/></svg>', PLUS = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="16" height="16" rx="4"/><path d="M12 8.500v7M8.500 12h7"/></svg>', PUNKTE = '<svg viewBox="0 0 24 24" class="voll" aria-hidden="true"><circle cx="5" cy="12" r="2.200"/><circle cx="12" cy="12" r="2.200"/><circle cx="19" cy="12" r="2.200"/></svg>', PFEIL = '<svg viewBox="0 0 40 56" aria-hidden="true"><path d="M20 5v44M5 34l15 16 15-16"/></svg>', KREUZ = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 3 17 17M17 3 3 17"/></svg>';
  // iPhone und iPad: Apple laesst keine Seite sich selbst ablegen, es geht nur ueber das Menue von Safari. Und das sitzt in jeder Fassung woanders:
  // bis iOS 18 ein Teilen-Zeichen unten in der Mitte, in iOS 26 drei Punkte unten rechts, ab iOS 27 im Menue der Adresse. "Adresse gedrueckt halten" geht ab iOS 26 immer.
  var fassung = +(/Version\/(\d+)/.exec(ua) || [0, 0])[1], fremd = ios && (!!navigator.brave || !/Version\/\d/.test(ua) || !/Safari\//.test(ua) || /FxiOS|EdgiOS|OPiOS|OPT\/|DuckDuckGo|Ddg\/|Focus\/|Ecosia|GSA\/|FBA[NV]|Instagram|Line\//.test(ua)) && !/CriOS/.test(ua);          // Brave gibt sich als Safari aus, hat aber navigator.brave
  function schritte() {                                                                    // {o: wohin der Pfeil zeigt, z: was am Pfeil steht, l: Schritte, n: Notiz}
    var home = "<b>Zum Home-Bildschirm</b> " + PLUS, mehr = "Tippe auf <b>Mehr anzeigen</b> und dann auf " + home + ".", fertig = "Tippe oben auf <b>Hinzufügen</b>. Lass „Als Web-App öffnen“ an.";
    if (fremd) return { o: "", l: ["Tippe unten auf <b>In Safari öffnen</b>.", "Dort geht diese Anleitung von selbst wieder auf."] };
    if (ios && /CriOS/.test(ua)) return { o: "obenrechts", z: "Hier oben ist Teilen", l: ["Tippe oben neben der Adresse auf <b>Teilen</b> " + TEILEN + ".", mehr, fertig] };
    if (ipad) return { o: "obenrechts", z: "Hier oben ist Teilen", l: ["Tippe oben rechts in Safari auf <b>Teilen</b> " + TEILEN + ". <small>Nicht da? Halte den Finger auf die Adresse, bis ein Menü aufgeht.</small>", "Tippe auf " + home + ". <small>Steht es nicht da, tippe zuerst auf „Mehr anzeigen“.</small>", fertig] };
    if (ios && fassung >= 27) return { o: "unten", z: "Hier gedrückt halten", l: ["Halte den Finger auf die <b>Adresse</b> in Safari, meistens ganz unten, bis ein Menü aufgeht. <small>Oder tippe auf das Zeichen links neben der Adresse.</small>", "Tippe auf <b>Teilen</b> " + TEILEN + ".", mehr, fertig] };
    if (ios && fassung === 26) return { o: "untenrechts", z: "Hier sind die Punkte", l: ["Tippe ganz unten rechts in Safari auf die <b>drei Punkte</b> " + PUNKTE + ". <small>Keine da? Halte den Finger auf die Adresse, bis ein Menü aufgeht.</small>", "Tippe auf <b>Teilen</b> " + TEILEN + ".", mehr, fertig] };
    if (ios) return { o: "unten", z: "Hier unten ist Teilen", l: ["Tippe ganz unten in der Mitte auf <b>Teilen</b> " + TEILEN + ".", "Schieb die Liste hoch und tippe auf " + home + ".", "Tippe oben auf <b>Hinzufügen</b>."] };
    if (mac && !chrom && !firefox) return { l: ["Klick oben in der Menüleiste auf <b>Ablage</b>.", "Wähl <b>Zum Dock hinzufügen</b>.", "Klick auf <b>Hinzufügen</b>. Das Symbol liegt dann unten im Dock."] };
    if (drin) return { o: "", l: ["Tippe unten auf <b>In Chrome öffnen</b>.", "Tippe dort auf <b>App installieren</b>."] };
    if (android && /SamsungBrowser/.test(ua)) return { o: "untenrechts", z: "Hier ist das Menü", l: ["Tippe ganz unten rechts auf die <b>drei Striche</b>.", "Tippe auf <b>Seite hinzufügen zu</b>.", "Wähl <b>Startbildschirm</b> und bestätige."] };
    if (android && /EdgA/.test(ua)) return { o: "unten", z: "Hier ist das Menü", l: ["Öffne unten das <b>Menü</b>.", "Tippe auf <b>Zum Telefon hinzufügen</b>.", "Bestätige mit <b>Installieren</b> oder <b>Hinzufügen</b>."] };
    if (android) return { o: "obenrechts", z: "Hier ist das Menü", l: ["Öffne oben rechts das Menü mit den <b>drei Punkten</b>." + (firefox ? " <small>Bei Firefox kann es auch unten sein.</small>" : ""), "Tippe auf <b>Zum Startbildschirm hinzufügen</b>" + (firefox ? " oder <b>Installieren</b>" : "") + ".", "Tippe auf <b>" + (firefox ? "Hinzufügen" : "App installieren") + "</b>."] };
    if (chrom) return { l: ["Öffne oben rechts das Menü mit den <b>drei Punkten</b>.", "Wähl <b>Streamen, speichern und teilen</b> und dann <b>Seite als App installieren</b>.", "Klick auf <b>Installieren</b>."] };
    return { l: ["Dieser Browser kann keine Web-Apps ablegen. Öffne die Seite auf dem iPhone oder iPad in Safari, auf dem Mac in Safari oder Chrome."] };
  }
  var vorher = null;
  function zu() { var h = D_.getElementById("apphilfe"); if (!h) return; h.remove(); if (vorher && vorher.focus) vorher.focus({ preventScroll: true }); }
  function auf(selbst) {                                                                  // selbst: ging von allein auf, dann darf der Browser sein Fenster nicht zeigen
    if (ruf && selbst !== true) { var r = ruf; ruf = null; r.prompt(); return; } if (drin && selbst !== true) { location.href = "intent://" + location.host + location.pathname + "?app=1#Intent;scheme=https;package=com.android.chrome;end"; } mitgeben(); zu(); vorher = D_.activeElement; var l = false; try { l = ["nb_aktien", "nb_reisen"].some(function (k) { var x = JSON.parse(localStorage.getItem(k)); return x && x.merk && x.merk.length; }); } catch (e) { }
    var h = D_.createElement("div"), S = schritte(), hier = location.host + basis + (/\/app\.html/.test(location.pathname) ? "app.html" : SEITE === "btc" ? "" : SEITE + ".html") + "?app=1"; h.id = "apphilfe"; h.setAttribute("role", "dialog"); h.setAttribute("aria-modal", "true"); h.setAttribute("aria-labelledby", "apptitel"); if (S.o) h.className = "mitpfeil " + S.o;
    h.innerHTML = '<div class="karte"><button type="button" class="zumachen" aria-label="Schließen">' + KREUZ + '</button><header><img src="app/' + SEITE + '-180.png" width="60" height="60" alt=""><div><h2 id="apptitel" tabindex="-1">' + NAME + " als App</h2><p>" + (fremd ? "Diese Seite ist gerade nicht in Safari offen. Am sichersten klappt es dort." : drin ? "Diese Seite ist gerade in einer anderen App offen. Installieren geht nur im richtigen Browser." : ios ? "Apple erlaubt das nur über das Menü von Safari. " + ["", "", "Zwei", "Drei", "Vier"][S.l.length] + " Schritte:" : "Eigenes Symbol, ganzer Bildschirm, letzter Stand auch ohne Internet.") + "</p></div></header><ol>" + S.l.map(function (t) { return "<li><span>" + t + "</span></li>"; }).join("") + "</ol>" + (drin ? '<div class="sonst"><a class="gross" href="intent://' + location.host + location.pathname + '?app=1#Intent;scheme=https;package=com.android.chrome;end">In Chrome öffnen</a><button type="button" data-applink="https://' + hier + '">Link kopieren</button></div>' : android ? '<div class="sonst"><p>Für iPhone und andere Browser gibt es eine eigene Seite:</p><a href="app.html">Alle Anleitungen</a></div>' : "") + (ios ? '<div class="sonst">' + (fremd ? "" : "<p>Fehlt der Punkt? Dann bist du nicht in Safari:</p>") + '<a href="x-safari-' + location.protocol + "//" + hier + '"' + (fremd ? ' class="gross"' : "") + '>In Safari öffnen</a><button type="button" data-applink="https://' + hier + '">Link kopieren</button></div>' : "") + (ios && l && !fremd ? '<p class="klein">Watchlist und Merkliste kommen mit (Cookie für 15 Minuten).</p>' : "") + "</div>" + (S.o ? '<div class="zeiger" aria-hidden="true"><span>' + S.z + "</span>" + PFEIL + "</div>" : "");
    h.addEventListener("click", function (e) { if (e.target === h || e.target.closest && e.target.closest(".zumachen")) zu(); }); D_.body.appendChild(h); D_.getElementById("apptitel").focus({ preventScroll: true });
  }
  addEventListener("keydown", function (e) { if (e.key === "Escape" && D_.getElementById("apphilfe")) { e.stopImmediatePropagation(); zu(); } }, true);
  function kopiert(k) { k.textContent = "Kopiert"; setTimeout(function () { k.textContent = "Link kopieren"; }, 2500); }
  function kopiere(k) {
    var t = k.getAttribute("data-applink"), alt = function () { var f = D_.createElement("textarea"); f.value = t; f.style.cssText = "position:fixed;left:-99px;top:0"; D_.body.appendChild(f); f.select(); try { if (D_.execCommand("copy")) kopiert(k); } catch (x) { } f.remove(); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).then(function () { kopiert(k); }, alt); else alt();
  }
  D_.addEventListener("click", function (e) { var k = e.target.closest && e.target.closest("[data-applink]"); if (k) { kopiere(k); return; } if (e.target.closest && e.target.closest("#apphilfe li")) { var p = D_.querySelector("#apphilfe .zeiger"); if (p) { p.classList.remove("hops"); void p.offsetWidth; p.classList.add("hops"); } } });
  D_.addEventListener("click", function (e) { var z = e.target.closest ? e.target : e.target.parentNode; if (z && z.closest && z.closest("[data-app]")) { e.preventDefault(); if (z.closest("[data-app]").getAttribute("data-app") === "weg") { try { localStorage.setItem("nb_app2", "weg"); } catch (x) { } var c = D_.getElementById("appchip"); if (c) c.remove(); } else auf(); } });

  // Auf Handy und iPad steht unten auf der Startansicht ein kleiner Hinweis, bis man ihn wegtippt oder die App hat
  addEventListener("DOMContentLoaded", function () {
    var ja = web && !app && (ios || android) && (D_.getElementById("start") || D_.getElementById("fuss")), w = null; try { w = localStorage.getItem("nb_app2"); } catch (e) { } if (!ja || w === "weg") return;
    if (D_.getElementById("holen")) return; var c = D_.createElement("div"), gr = D_.getElementById("drei"); c.id = "appchip"; c.setAttribute("data-app", "auf"); c.innerHTML = '<img src="app/' + SEITE + '-180.png" width="48" height="48" alt="" loading="lazy"><p><b>' + NAME + (android ? " installieren" : ipad ? " aufs iPad" : " aufs iPhone") + "</b><span>Eigenes Symbol, öffnet wie eine App</span></p><button type='button' data-app='auf'>Los</button><button type='button' class='zumachen' data-app='weg' aria-label='Hinweis ausblenden'>" + KREUZ + "</button>"; if (gr) { gr.insertAdjacentElement("beforebegin", c); return; } ja.appendChild(c);
  });
  addEventListener("DOMContentLoaded", function () {
    if (!W.NB_OHNE3D) return; var s = D_.getElementById("start"); if (!s) return; var p = D_.createElement("p"); p.id = "flachhinweis"; p.innerHTML = (lies(FLACH) === "auto" ? "Das 3D-Gebäude ist aus, weil dein Gerät es zuletzt nicht laden konnte." : "Das 3D-Gebäude ist aus.") + " <button type='button' class='alslink' data-start='3d'>Wieder einschalten</button>"; s.appendChild(p);
  });
  addEventListener("DOMContentLoaded", function () { if (!web || app || !/[?&]app=1/.test(location.search)) return; try { history.replaceState(history.state, "", location.pathname + location.search.replace(/([?&])app=1&?/, "$1").replace(/[?&]$/, "") + location.hash); } catch (e) { } if (!(android && D_.getElementById("holen"))) setTimeout(function () { auf(true); }, 700); });
  W.NBAPP = { vergiss: weg, text: function () { return schritte().l.map(function (t, i) { return "- " + (i + 1) + ". " + t.replace(/<svg[\s\S]*?<\/svg>/g, "").replace(/<[^>]+>/g, "").replace(/\s+/g, " ").replace(/ ([.,])/g, "$1").trim(); }).join("\n"); }, auf: auf, zu: zu, app: app, kann: function () { return !!ruf; }, geraet: ios ? "ios" : android ? "android" : mac ? "mac" : "pc", eingebettet: drin, modus: modusHtml, info: function () { return "<section><h3>Aussehen</h3><p style='margin-top:8px'>Hell liest sich draußen in der Sonne besser.</p>" + modusHtml() + "</section>" + (app || !web ? "" : "<section><h3>Als App</h3><p style='margin-top:8px'>Du kannst die Seite wie eine App auf den Homescreen oder ins Dock legen. Sie öffnet sich dann ohne Browserleiste und zeigt den letzten Stand auch ohne Internet.</p><button type='button' class='mehrzeigen' data-app='auf'>So geht es</button> <a class='mehrzeigen' href='app.html'>Für iPhone und Android</a></section>"); } };
})();
