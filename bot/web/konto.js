/* NecroBull: Konto. Registrieren, Einloggen, Ausloggen, auf allen Seiten gleich. Der Dienst dazu steht in bot/ki_dienst/konto.js (Cloudflare).
   Das Passwort verlaesst dieses Geraet nicht: Aus ihm wird hier ein Schluessel gerechnet, nur der geht zum Dienst.
   Die Tuer erscheint erst, wenn der Dienst Konten kann (NB_DIENST.konto, das prueft bot/ki.py bei jedem Lauf). Ist er einmal weg, kommt man trotzdem auf die Seite.
   Die Tuer ist kein Tresor: Die Zahlen der Seite sind oeffentlich. Wirklich geschuetzt sind die Konten und die Familien-Abstimmungen, die liegen nur beim Dienst. */
var NBKonto = (function () {
  "use strict";
  var W = window, D_ = document, CFG = __DIENST__ || {}, RUNDEN = 600000, NB = "\u00a0", K = null, F = null, vorher = null, wartend = [], OFFEN = "nb_offen";
  // Seiten, die ohne Konto gehen: die Anleitung fuers Handy und die Abstimmung hinter dem Familien-Link
  var FREI = /\/(app|abstimmung)\.html$/.test(location.pathname), kannKrypto = !!(W.crypto && crypto.subtle && W.TextEncoder);

  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function b64(b) { return btoa(String.fromCharCode.apply(null, new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
  function von64(t) { var s = atob(t.replace(/-/g, "+").replace(/_/g, "/")), o = new Uint8Array(s.length); for (var i = 0; i < s.length; i++) o[i] = s.charCodeAt(i); return o; }
  function salz() { return b64(crypto.getRandomValues(new Uint8Array(16))); }
  function schluessel(pw, s) {                                                            // 600.000 Runden: dauert hier unter einer Sekunde und macht Durchprobieren sehr teuer
    var e = new TextEncoder(); return crypto.subtle.importKey("raw", e.encode(pw.normalize("NFKC")), "PBKDF2", false, ["deriveBits"]).then(function (k) { return crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: von64(s), iterations: RUNDEN }, k, 256); }).then(b64);
  }

  // ================================================================ Speicher und Dienst
  function lies() { K = null; try { var x = JSON.parse(localStorage.getItem("nb_konto")); if (x && /^[\w-]{43}$/.test(x.s) && x.n) K = x; } catch (e) { } return K; }
  function merke(r) { K = r ? { s: r.s, i: r.id, n: r.name, t: Date.now() } : null; try { if (K) localStorage.setItem("nb_konto", JSON.stringify(K)); else localStorage.removeItem("nb_konto"); } catch (e) { } melde(); }
  function melde() { knoepfe(); try { dispatchEvent(new Event("nbkonto")); } catch (e) { } }
  function ruf(pfad, a, ohne) {                                                           // Antwort kommt immer als {…}, Fehler stehen in .fehler. "netz" = nicht erreichbar
    if (!CFG.u) return Promise.resolve({ fehler: "netz" }); a = a || {}; if (K && !ohne && !a.s) a.s = K.s; var ab = W.AbortController ? new AbortController() : null, u = setTimeout(function () { if (ab) ab.abort(); }, 15000);
    return fetch(CFG.u + pfad, { method: "POST", headers: { "Content-Type": "text/plain" }, body: JSON.stringify(a), signal: ab ? ab.signal : undefined }).then(function (r) { return r.json().catch(function () { return { fehler: "dienst" }; }); }).catch(function () { return { fehler: "netz" }; })
      .then(function (r) { clearTimeout(u); if (r.dienst) r = { fehler: "dienst" }; if (r.fehler === "raus" && a.s && K && a.s === K.s) { merke(null); if (!FREI) tuer(); } return r; });          // {dienst: …} antwortet eine alte Fassung, die Konten noch nicht kennt
  }

  // ================================================================ Texte
  var SAGT = {
    nameform: "Der Benutzername braucht 2 bis 20 Zeichen. Erlaubt sind Buchstaben, Zahlen, Leerzeichen, Punkt und Strich.", mailform: "Die E-Mail-Adresse sieht nicht richtig aus. Prüf sie noch einmal.",
    name: "Diesen Benutzernamen gibt es schon. Nimm einen anderen.", mail: "Mit dieser E-Mail gibt es schon ein Konto. Tippe oben auf „Einloggen“.", falsch: "Name oder Passwort stimmt nicht.",
    bremse: "Das waren viele Versuche auf einmal. Warte eine Minute und probier es dann noch einmal.", voll: "Gerade geht das Registrieren nicht. Versuch es in einer Stunde noch einmal.", netz: "Der Dienst antwortet gerade nicht. Prüf dein Internet und versuch es noch einmal.", dienst: "Der Dienst antwortet gerade nicht. Versuch es in ein paar Minuten noch einmal.", raus: "Du bist nicht mehr eingeloggt. Log dich noch einmal ein.", anfrage: "Das hat nicht geklappt. Lade die Seite neu und versuch es noch einmal."
  };
  function sagt(r) { return r.fehler === "gesperrt" ? "Zu viele falsche Versuche. In " + (r.warte > 1 ? r.warte + " Minuten" : "einer Minute") + " geht es wieder." : r.fehler === "falsch" && r.noch && r.noch < 4 ? "Das stimmt nicht. Noch " + (r.noch === 1 ? "ein Versuch" : r.noch + " Versuche") + ", dann ist zehn Minuten Pause." : SAGT[r.fehler] || SAGT.anfrage; }
  var SCHWACH = " 12345678 123456789 1234567890 11111111 00000000 87654321 passwort passwort1 passwort123 password password1 password123 qwertzui qwertyui qwertzuiop hallo123 hallohallo schatz123 abcd1234 abc12345 1q2w3e4r iloveyou sonnenschein fussball bayern123 necrobull necrobull1 ";
  function pwFehler(p, name, mail) {
    var k = p.toLowerCase(); if (p.length < 8) return "Das Passwort braucht mindestens 8 Zeichen."; if (p.length > 200) return "Das Passwort ist zu lang."; if (SCHWACH.indexOf(" " + k + " ") >= 0 || /^(.)\1+$/.test(k)) return "Dieses Passwort errät man sofort. Nimm ein anderes.";
    if (name && k.replace(/\d+$/, "") === name.toLowerCase() || mail && k === mail.toLowerCase()) return "Nimm nicht deinen Namen oder deine E-Mail als Passwort."; return "";
  }

  // ================================================================ Tuer und Kontofenster
  var I = { zu: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 3 17 17M17 3 3 17"/></svg>', kopf: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8.200" r="4.200"/><path d="M3.800 21a8.200 8.200 0 0 1 16.400 0z"/></svg>' };
  function feld(k, name, art, dazu, hilfe) { return '<label class="nk-feld"><span>' + name + "</span><input name=\"" + k + '" type="' + art + '" ' + dazu + " required>" + (art === "password" ? '<button type="button" class="nk-zeig" data-nk="zeig" aria-label="Passwort anzeigen" aria-pressed="false">Zeigen</button>' : "") + (hilfe ? "<small>" + hilfe + "</small>" : "") + "</label>"; }
  var klein = 'autocapitalize="none" autocorrect="off" spellcheck="false" ', FORM = {
    rein: { titel: "Einloggen", knopf: "Einloggen", felder: function () { return feld("wer", "Benutzername oder E-Mail", "text", klein + 'autocomplete="username" maxlength="250" enterkeyhint="next"') + feld("pw", "Passwort", "password", 'autocomplete="current-password" maxlength="200" enterkeyhint="go"'); }, unten: '<button type="button" class="nk-link" data-nk="not">Passwort vergessen?</button>' },
    neu: { titel: "Registrieren", knopf: "Konto anlegen", felder: function () { return feld("name", "Benutzername", "text", klein + 'autocomplete="username" maxlength="20" enterkeyhint="next"', "So sehen dich die anderen in der Abstimmung.") + feld("mail", "E-Mail", "email", klein + 'autocomplete="email" inputmode="email" maxlength="250" enterkeyhint="next"') + feld("pw", "Passwort", "password", 'autocomplete="new-password" maxlength="200" minlength="8" enterkeyhint="go"', "Mindestens 8 Zeichen. Am einfachsten nimmst du das, was dein Gerät vorschlägt."); }, unten: "" },
    not: { titel: "Neues Passwort", knopf: "Passwort speichern", vor: "Beim Registrieren hast du einen Notfall-Code bekommen, zum Beispiel <b>K7M2-P9XW-4TQD-H3RN</b>. Mit ihm setzt du ein neues Passwort.", felder: function () { return feld("wer", "Benutzername oder E-Mail", "text", klein + 'autocomplete="username" maxlength="250" enterkeyhint="next"') + feld("code", "Notfall-Code", "text", klein + 'autocomplete="off" maxlength="30" enterkeyhint="next"') + feld("pw", "Neues Passwort", "password", 'autocomplete="new-password" maxlength="200" minlength="8" enterkeyhint="go"', "Mindestens 8 Zeichen."); }, unten: '<button type="button" class="nk-link" data-nk="rein">Zurück zum Einloggen</button>' },
    aendern: { titel: "Passwort ändern", knopf: "Passwort ändern", felder: function () { return '<input type="text" class="nurvorlesen" autocomplete="username" tabindex="-1" aria-hidden="true" readonly value="' + esc(K ? K.n : "") + '">' + feld("alt", "Jetziges Passwort", "password", 'autocomplete="current-password" maxlength="200" enterkeyhint="next"') + feld("pw", "Neues Passwort", "password", 'autocomplete="new-password" maxlength="200" minlength="8" enterkeyhint="go"', "Mindestens 8 Zeichen. Andere Geräte müssen sich danach neu einloggen."); }, unten: '<button type="button" class="nk-link" data-nk="konto">Zurück</button>' },
    neuercode: { titel: "Neuer Notfall-Code", knopf: "Code zeigen", vor: "Der alte Code gilt danach nicht mehr.", felder: function () { return feld("alt", "Dein Passwort", "password", 'autocomplete="current-password" maxlength="200" enterkeyhint="go"'); }, unten: '<button type="button" class="nk-link" data-nk="konto">Zurück</button>' },
    weg: { titel: "Konto löschen", knopf: "Endgültig löschen", vor: "Dein Konto und deine Sterne werden gelöscht. Abstimmungen, bei denen noch andere mit Konto dabei sind, bleiben für sie da. Das kann man nicht rückgängig machen.", felder: function () { return feld("alt", "Dein Passwort", "password", 'autocomplete="current-password" maxlength="200" enterkeyhint="go"'); }, unten: '<button type="button" class="nk-link" data-nk="konto">Zurück</button>' }
  };
  function datenschutz() { return '<details class="nk-mehr"><summary>Was wird gespeichert?</summary><p>Dein Benutzername und deine Abstimmungen, bei Cloudflare. Von E-Mail und Passwort liegt dort nur ein Fingerabdruck, aus dem man sie nicht ablesen kann. Dein Passwort verlässt dieses Gerät nicht.</p><p>Die E-Mail wird nur zum Einloggen gebraucht. Mails bekommst du keine. Dein Konto kannst du jederzeit selbst löschen.</p></details>'; }
  function formular(k) { var f = FORM[k]; return (f.vor ? '<p class="nk-vor">' + f.vor + "</p>" : "") + '<form class="nk-form" data-form="' + k + '" novalidate>' + f.felder() + '<p class="nk-fehler" role="alert"></p><button type="submit" class="nk-los">' + f.knopf + "</button></form>" + f.unten; }
  function reiter(k) { return k === "rein" || k === "neu" ? '<div class="nk-reiter" role="group" aria-label="Einloggen oder registrieren"><button type="button" data-nk="rein" aria-pressed="' + (k === "rein") + '">Einloggen</button><button type="button" data-nk="neu" aria-pressed="' + (k === "neu") + '">Registrieren</button></div>' : ""; }
  function codeText(c) { return c.toUpperCase().match(/.{4}/g).join("-"); }
  function seite(k, x) {                                                                  // Inhalt je nach Schritt
    if (k === "code") return '<h2 id="nktitel" tabindex="-1">Dein Notfall-Code</h2><p class="nk-vor">Schreib ihn auf oder mach einen Screenshot. Vergisst du dein Passwort, kommst du nur damit wieder rein.</p><p class="nk-code" translate="no">' + codeText(x) + '</p><div class="nk-zwei"><button type="button" class="nk-leer" data-nk="kopier" data-t="' + codeText(x) + '">Kopieren</button><button type="button" class="nk-los" data-nk="fertig">Weiter</button></div>';
    if (k === "konto") return '<h2 id="nktitel" tabindex="-1">' + esc(K ? K.n : "") + '</h2><ul class="nk-liste"><li><a href="reisen.html#merkliste/abstimmung" data-nk="zuwahl">Familien-Abstimmung</a></li><li><button type="button" data-nk="aendern">Passwort ändern</button></li><li><button type="button" data-nk="neuercode">Neuer Notfall-Code</button></li><li><button type="button" data-nk="abmelden">Ausloggen</button></li><li><button type="button" data-nk="aballe">Auf allen Geräten ausloggen</button></li><li><button type="button" class="rot" data-nk="weg">Konto löschen</button></li></ul>' + datenschutz();
    return '<h2 id="nktitel" tabindex="-1"' + (reiter(k) ? ' class="nurvorlesen"' : "") + ">" + FORM[k].titel + "</h2>" + reiter(k) + (kannKrypto ? formular(k) : "<p class='nk-vor'>Dein Browser ist zu alt zum Einloggen. Mach ein Update oder nimm einen anderen Browser.</p><button type='button' class='nk-leer nk-breit' data-nk='ohne'>Ohne Einloggen weiter</button>") + (k === "neu" ? datenschutz() : "");
  }
  var RUF = { neu: "Komm rein!", rein: "Schön, dass du wieder da bist!", not: "Kein Problem, das kriegen wir hin.", code: "Schreib dir den Code auf!" };          // sagt die Figur auf dem Dach
  function zeichne(k, x) { if (!F) return; F.k = k; if (F.bild) { clearTimeout(F.uhr); F.uhr = setTimeout(function () { if (F && F.bild && F.k === k) F.bild.sage("krypto", RUF[k] || ""); }, F.war ? 120 : 900); F.war = 1; } var i = F.el.querySelector(".nk-inhalt"); i.innerHTML = seite(k, x); var t = D_.getElementById("nktitel"); F.el.setAttribute("aria-label", t.textContent); var e = W.matchMedia && matchMedia("(pointer:fine)").matches && i.querySelector("input[name]"); (e || t).focus({ preventScroll: true }); F.el.querySelector(".nk-rolle").scrollTop = 0; }
  function oeffne(fest, k, x) {                                                           // fest: die Tuer vor der ganzen Seite, sonst ein Fenster darueber
    if (F) { if (F.fest === fest) return zeichne(k, x); F.el.remove(); F = null; } vorher = vorher || D_.activeElement; var el = D_.createElement("div"); el.id = "nkonto"; el.className = fest ? "nk-tor" : "nk-fenster"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true");
    el.innerHTML = '<div class="nk-rolle">' + (fest ? '<div class="nk-schau" aria-hidden="true"></div><div class="nk-karte"><p class="nk-marke">NecroBull</p><p class="nk-worum">Krypto, Aktien und Reisen an einem Ort.</p>' : '<div class="nk-karte"><button type="button" class="nk-zu" data-nk="zu" aria-label="Schließen">' + I.zu + "</button>") + '<div class="nk-inhalt"></div></div></div>';
    F = { el: el, fest: fest, k: k }; D_.body.appendChild(el); D_.documentElement.classList.add("nk-auf"); still(); if (fest && W.NBHimmel) try { F.bild = NBHimmel.strasse(el.querySelector(".nk-schau"), { form: function (w, h) { var o = parseFloat(getComputedStyle(el.querySelector(".nk-schau")).paddingTop) || 0; return w > (h - o) * 1.5 ? { form: "block", oben: 47 + o, licht: [.87, .25], boden: .14, berg: h * .5, r: 13 } : { form: "block", oben: Math.max(40, h * .1), licht: [.85, .13], boden: .085, berg: h * .3, r: 24 }; } }); } catch (e) { if (W.console) console.error(e); } zeichne(k, x);
  }
  function still() { if (F) Array.prototype.forEach.call(D_.body.children, function (c) { if (c !== F.el && !/^(SCRIPT|STYLE|NOSCRIPT)$/.test(c.tagName) && c.id !== "nkzettel" && !c.hasAttribute("inert")) { c.setAttribute("inert", ""); c.setAttribute("data-nkinert", ""); } }); }          // was hinter der Tuer liegt, ist weder antippbar noch wird es vorgelesen
  function zu() { if (!F) return; F.el.remove(); F = null; D_.documentElement.classList.remove("nk-auf"); Array.prototype.forEach.call(D_.querySelectorAll("[data-nkinert]"), function (c) { if (!(c.id === "start" && D_.body.classList.contains("offen"))) c.removeAttribute("inert"); c.removeAttribute("data-nkinert"); }); if (vorher && vorher.focus && D_.contains(vorher)) vorher.focus({ preventScroll: true }); vorher = null; try { dispatchEvent(new Event("resize")); } catch (e) { } }
  function tuer() { var k = "neu"; try { if (localStorage.getItem("nb_war")) k = "rein"; } catch (e) { } oeffne(true, k); }                       // wer auf diesem Geraet schon einmal drin war, sieht gleich "Einloggen"
  function drin(r) { merke(r); try { localStorage.setItem("nb_war", "1"); } catch (e) { } }
  function weiter() { zu(); var l = wartend; wartend = []; l.forEach(function (f) { f(); }); }

  // ================================================================ Absenden
  function sende(f) {
    var k = f.getAttribute("data-form"), v = {}, knopf = f.querySelector(".nk-los"), fe = f.querySelector(".nk-fehler"), text = FORM[k].knopf; Array.prototype.forEach.call(f.querySelectorAll("input[name]"), function (i) { v[i.name] = i.name === "pw" || i.name === "alt" ? i.value : i.value.trim(); i.removeAttribute("aria-invalid"); });
    var schlecht = function (t, n) { fe.innerHTML = esc(t); knopf.disabled = false; knopf.textContent = text; var i = n && f.querySelector('[name="' + n + '"]'); if (i) { i.setAttribute("aria-invalid", "true"); i.focus(); } return false; };
    var leer = Object.keys(v).filter(function (n) { return !v[n]; })[0]; if (leer) return schlecht("Hier fehlt noch etwas.", leer);
    if (k !== "rein" && v.pw !== undefined) { var p = pwFehler(v.pw, v.name || K && K.n, v.mail); if (p) return schlecht(p, "pw"); } if (k === "neu" && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.mail)) return schlecht(SAGT.mailform, "mail");
    fe.textContent = ""; knopf.disabled = true; knopf.textContent = "Einen Moment"; var s = salz(), lauf, eigen = K ? K.n : "";
    var mitAlt = function (dann) { return ruf("/konto", { tu: "salz", wer: eigen }, true).then(function (r) { return r.fehler ? r : schluessel(v.alt, r.salz).then(dann); }); };
    if (k === "neu") lauf = schluessel(v.pw, s).then(function (x) { return ruf("/konto", { tu: "neu", name: v.name, mail: v.mail, salz: s, pw: x }, true); });
    else if (k === "rein") lauf = ruf("/konto", { tu: "salz", wer: v.wer }, true).then(function (r) { return r.fehler ? r : schluessel(v.pw, r.salz).then(function (x) { return ruf("/konto", { tu: "rein", wer: v.wer, pw: x }, true); }); });
    else if (k === "not") lauf = schluessel(v.pw, s).then(function (x) { return ruf("/konto", { tu: "not", wer: v.wer, code: v.code, salz: s, neu: x }, true); });
    else if (k === "aendern") lauf = mitAlt(function (x) { return schluessel(v.pw, s).then(function (y) { return ruf("/konto", { tu: "passwort", pw: x, salz: s, neu: y }); }); });
    else lauf = mitAlt(function (x) { return ruf("/konto", { tu: k === "weg" ? "weg" : "neuerCode", pw: x }); });
    lauf.catch(function (e) { if (W.console) console.error(e); return { fehler: "anfrage" }; }).then(function (r) {
      if (!D_.contains(f)) return; if (r.fehler) { schlecht(r.fehler === "falsch" && k === "not" ? "Name oder Notfall-Code stimmt nicht." : r.fehler === "falsch" && k !== "rein" && !(r.noch < 4) ? "Das Passwort stimmt nicht." : sagt(r), { nameform: "name", mailform: "mail", name: "name", mail: "mail", falsch: k === "rein" ? "pw" : k === "not" ? "code" : "alt" }[r.fehler]); if (r.fehler === "netz" || r.fehler === "dienst") notausgang(f); return; }
      if (k === "neu" || k === "not") { drin(r); zeichne("code", r.not); } else if (k === "rein") { drin(r); weiter(); } else if (k === "neuercode") zeichne("code", r.not); else if (k === "weg") { merke(null); try { localStorage.removeItem("nb_war"); } catch (e) { } zettel("Dein Konto ist gelöscht."); zu(); if (CFG.konto && !FREI) tuer(); } else { zettel("Dein neues Passwort gilt ab jetzt."); zeichne("konto"); }
    }); return false;
  }
  function notausgang(f) { if (!F || !F.fest || F.el.querySelector("[data-nk=ohne]")) return; f.insertAdjacentHTML("afterend", '<button type="button" class="nk-leer nk-breit" data-nk="ohne">Diesmal ohne Einloggen weiter</button>'); }          // der Dienst ist weg: Niemand soll deswegen vor der Tuer stehen
  function zettel(t) { var z = D_.getElementById("nkzettel"); if (!z) { z = D_.createElement("p"); z.id = "nkzettel"; z.setAttribute("role", "status"); D_.body.appendChild(z); } z.textContent = t; z.classList.add("da"); clearTimeout(z.u); z.u = setTimeout(function () { z.classList.remove("da"); }, 3200); }

  // ================================================================ Knoepfe
  D_.addEventListener("submit", function (e) { var f = e.target; if (f && f.classList && f.classList.contains("nk-form")) { e.preventDefault(); e.stopPropagation(); sende(f); } }, true);
  D_.addEventListener("click", function (e) {
    var t = e.target.closest ? e.target : e.target.parentNode, k = t && t.closest && t.closest("[data-nk]"); if (F && !F.fest && e.target === F.el.querySelector(".nk-rolle")) return zu(); if (!k) return; var a = k.getAttribute("data-nk"); if (a !== "zuwahl") e.preventDefault(); e.stopPropagation();
    if (a === "zeig") { var i = k.parentNode.querySelector("input"), an = i.type === "password"; i.type = an ? "text" : "password"; k.textContent = an ? "Verbergen" : "Zeigen"; k.setAttribute("aria-pressed", an); k.setAttribute("aria-label", an ? "Passwort verbergen" : "Passwort anzeigen"); i.focus(); }
    else if (a === "zu") zu(); else if (a === "zuwahl") zu(); else if (a === "fertig") { if (F && F.fest || wartend.length) weiter(); else if (K) zeichne("konto"); else zu(); } else if (a === "ohne") { try { sessionStorage.setItem(OFFEN, "1"); } catch (x) { } weiter(); }
    else if (a === "kopier") { var c = k.getAttribute("data-t"), ja = function () { k.textContent = "Kopiert"; setTimeout(function () { k.textContent = "Kopieren"; }, 2200); }, auch = function () { var r = D_.createRange(); r.selectNodeContents(F.el.querySelector(".nk-code")); var s = getSelection(); s.removeAllRanges(); s.addRange(r); try { if (D_.execCommand("copy")) ja(); } catch (x) { } }; if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(c).then(ja, auch); else auch(); }
    else if (a === "abmelden" || a === "aballe") { ruf("/konto", { tu: "raus", alle: a === "aballe" ? 1 : 0 }); merke(null); zu(); if (CFG.konto && !FREI) tuer(); else zettel("Du bist ausgeloggt."); }
    else if (a === "auf") auf(); else if (FORM[a]) { if (F) zeichne(a); else oeffne(false, a); } else if (a === "konto") { if (F) zeichne("konto"); else auf(); }
  }, true);
  D_.addEventListener("input", function (e) { var i = e.target; if (i.name === "code" && i.closest && i.closest(".nk-form")) { var v = i.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 16), m = v.match(/.{1,4}/g); if (i.selectionStart === i.value.length) i.value = m ? m.join("-") : ""; } });
  addEventListener("keydown", function (e) {
    if (!F) return; if (e.key === "Escape") { e.stopImmediatePropagation(); if (!F.fest) zu(); return; } if (e.key !== "Tab") return;
    var l = Array.prototype.filter.call(F.el.querySelectorAll("button,input,a,summary"), function (x) { return !x.disabled && x.offsetParent; }), a = l[0], z = l[l.length - 1]; if (e.shiftKey && (D_.activeElement === a || !F.el.contains(D_.activeElement))) { e.preventDefault(); z.focus(); } else if (!e.shiftKey && D_.activeElement === z) { e.preventDefault(); a.focus(); }
  }, true);
  function knoepfe() {                                                                    // oben neben Hell und Dunkel, auf dem Handy unten bei "Aussehen"
    if (!CFG.konto && !K) return; var k = D_.getElementById("kopf"), b = D_.getElementById("nkknopf"), n = K ? K.n : ""; if (k && !b) { b = D_.createElement("button"); b.id = "nkknopf"; b.type = "button"; b.setAttribute("data-nk", "auf"); k.appendChild(b); }
    if (b) { b.innerHTML = K ? "<b>" + esc(n.charAt(0).toUpperCase()) + "</b>" : I.kopf; b.title = K ? "Konto von " + n : "Einloggen"; b.setAttribute("aria-label", b.title); }
    Array.prototype.forEach.call(D_.querySelectorAll(".moduswahl"), function (m) { var z = m.previousElementSibling; if (!z || !z.classList.contains("nk-zeile")) { z = D_.createElement("div"); z.className = "nk-zeile"; m.parentNode.insertBefore(z, m); } z.innerHTML = K ? "<p>Eingeloggt als <b>" + esc(n) + '</b></p><button type="button" class="nk-leer" data-nk="auf">Konto</button>' : '<p>Du bist nicht eingeloggt.</p><button type="button" class="nk-leer" data-nk="auf">Einloggen</button>'; });
  }
  function auf(k) { if (K) oeffne(false, k || "konto"); else { var w = "neu"; try { if (localStorage.getItem("nb_war")) w = "rein"; } catch (e) { } oeffne(false, k && FORM[k] ? k : w); } }
  function brauche(f, k) { if (K) { f(); return; } wartend = [f]; auf(k); }                 // f laeuft, sobald jemand eingeloggt ist

  // ================================================================ Start
  function start() {
    lies(); if (CFG.konto && !K && !FREI) { var o = null; try { o = sessionStorage.getItem(OFFEN); } catch (e) { } if (!o) tuer(); }
    if (K && Date.now() - (K.t || 0) > 432e5) ruf("/konto", { tu: "ich" }).then(function (r) { if (r.name && K) { K.t = Date.now(); K.n = r.name; try { localStorage.setItem("nb_konto", JSON.stringify(K)); } catch (e) { } melde(); } });          // zweimal am Tag nachsehen, ob das Konto noch gilt
  }
  addEventListener("storage", function (e) { if (e.key !== "nb_konto") return; var war = !!K; lies(); if (K && !war && F && F.fest) weiter(); else if (!K && war && CFG.konto && !FREI) tuer(); melde(); });          // in einem anderen Tab ein- oder ausgeloggt
  if (D_.body) start(); addEventListener("DOMContentLoaded", function () { if (!K && !F) start(); still(); setTimeout(function () { knoepfe(); still(); }, 0); });

  return { an: function () { return !!CFG.konto; }, u: CFG.u || "", ich: function () { return K ? { id: K.i, name: K.n } : null; }, ruf: ruf, sagt: sagt, auf: auf, zu: zu, brauche: brauche, esc: esc, zettel: zettel, rechnen: { schluessel: schluessel, pwFehler: pwFehler, codeText: codeText } };
})();
