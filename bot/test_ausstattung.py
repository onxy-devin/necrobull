"""Prueft das Lesen der Haus-Websites mit nachgestellten Seiten, ohne Internet. python3 test_ausstattung.py"""
import http.server, json, sys, threading, time, urllib.parse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import aktien_quellen as AQ
AQ.ATEM = 0
import ausstattung as A

N = ["Pool", "Klima", "WLAN", "Küche", "Wasch", "Park", "Strand", "Balkon", "Tiere", "Whirl", "Meer", "Arbeit", "Sauna", "Kamin", "Lade"]
def bits(t, art=0): x = A.merkmale(A.text("<html><body>" + t + "</body></html>"), art); return {n for i, n in enumerate(N) if x & 1 << i}


def test_woerter():
    for t, soll in (("Unser Wellnessbereich mit finnischer Sauna, Biosauna und Infrarotkabine", "Sauna"), ("Leider haben wir keine Sauna.", ""), ("Entspannen Sie in der Sauna. Keine Haustiere.", "Sauna"), ("Die Therme Meran mit Saunalandschaft ist 5 Minuten zu Fuß entfernt", ""),
        ("Öffentliches Hallenbad mit Sauna in der Nähe", ""), ("Panorama-Hallenbad und Saunawelt", "Pool Sauna"), ("Hallenbad im Dorf, 2 km entfernt", ""), ("Eigener Pool im Garten, kostenloser Parkplatz und WLAN", "Pool Park WLAN"), ("Hunde sind bei uns willkommen", "Tiere"), ("Haustiere sind nicht erlaubt", ""), ("Leider sind keine Hunde erlaubt", ""),
        ("Unsere Küche verwöhnt Sie mit Spezialitäten", ""), ("E-Bike Ladestation im Haus", ""), ("Ladestation für Elektroautos (Wallbox)", "Lade"), ("Romantischer Kamin in der Stube", "Kamin"), ("Whirlpool auf der Dachterrasse mit Bergblick", "Balkon Whirl"), ("Area benessere con sauna finlandese e piscina coperta. Parcheggio gratuito. Animali ammessi.", "Pool Park Tiere Sauna"),
        ("Animali non ammessi", ""), ("Free wifi, sauna and hot tub. Pets allowed.", "WLAN Tiere Whirl Sauna"), ("No pets allowed. No sauna.", ""), ('<img src=x alt="Sauna mit Blick auf die Berge">', "Sauna"), ("<script>var a='sauna pool'</script>", ""), ("Zimmer ohne Balkon", ""), ("Nicht nur zum Wandern: In unserer Sauna wird es warm", "Sauna"),
        ("Direkt neben dem öffentlichen Schwimmbad", ""), ("<li>Sauna</li><li>kein Aufzug</li>", "Sauna"), ("<li>kein Aufzug</li><li>Sauna</li>", "Sauna"), ("Freie Benutzung von Sauna und Whirlpool, nur wenige Minuten vom Zentrum entfernt.", "Whirl Sauna"), ("Sauna im Nachbarhotel gegen Gebühr", ""), ("Hallenbad, 3 km", "")):
        assert bits(t) == set(soll.split()), (t, bits(t), soll)
    assert bits("Voll ausgestattete Küche mit Geschirrspüler", 3) == {"Küche"} and not bits("Voll ausgestattete Küche mit Geschirrspüler", 0)


def test_wellness_ohne_sauna():
    U = A.UNSICHER; m = lambda t: A.merkmale(A.text("<body>" + t + "</body>")); assert m("Entspannen Sie in unserem Wellnessbereich") & U and not m("Unser Wellnessbereich mit Sauna") & U and not m("Zimmer mit Balkon") & U
    assert not bits("Die Therme Meran lädt ein. 25 Becken warten auf Sie. Die Pools bieten Attraktionen wie Whirlpools und Massagedüsen.") and bits("Die Therme Meran ist nah. Unser Pool im Garten ist beheizt.") == {"Pool"}


def test_bad_im_ort():
    """Das Hallenbad im Ort, die Therme nebenan und die Liste "Freizeit im Tal" gehoeren nicht zum Haus."""
    f = lambda t, art=6: bits(t, art) & {"Pool", "Whirl", "Sauna"}
    for t in ("Mit der Karte haben Sie EINTRITT in die Bäderlandschaft Cascade ACQUA in Sand in Taufers und den Eintritt in die Saunalandschaft Cascade zum ermäßigten Tarif.", "Tennis, Minigolf, Hallenbad und Sauna", "<h3>In der Umgebung</h3><ul><li>Sauna</li><li>Hallenbad</li></ul>", "Die Therme bietet 25 Pools und Saunen.", "Im Hotel nebenan können Sie die Sauna benutzen.", "Mar Dolomit: Hallenbad mit Sauna", "Freizeitangebote: Schwimmbad, Sauna", "Erleben Sie die faszinierenden Saunalandschaften des Cron 3 zum halben Preis!", "Sommer wie Winter lädt das <b>Erlebnisbad „Acquafun“</b> direkt gegenüber zu einem erfrischenden Sprung ins Wasser oder zu erholsamen Stunden in der alpinen <a>Saunawelt</a>, mit Dampfbad, Infrarotsauna, Whirlpool und vielem mehr, ein. Als unser Gast erhalten Sie <b>Sonderkonditionen</b> für die Saunalandschaft", "Das Erlebnisbad Acquarena (gratis mit der BrixenCard) in Brixen bietet Ihnen auf 12.000 m² Pools, Sauna, Fitness- und Wellnessanlagen.", "<h3>Sauna und Badespaß</h3><p>Die Erholung nach einem perfekten Urlaubstag erleben unsere Gäste kostenlos im Aquaforum Latsch.</p><p>Schwimmbad und viele verschiedene Saunen lassen Ihre Lebensgeister zurückkehren.</p>", "Das AquaForum hält eine bestens ausgestattete Saunalandschaft bereit. Regelmäßiges Saunieren tut gut. In den Saunen finden regelmäßig Aufgüsse statt. <br>Erdsauna, Panorama Sauna", "Das Erlebnisbad Cascade: <br> - Sportpool - Babypool - Outdoor Pool - Naturbadeteich - 6 Sauna- und Wärmekabinen - Outdoorsauna"): assert not f(t), (t, f(t))
    for t, soll in (("<h3>Umgebung</h3><h3>Ausstattung</h3><ul><li>Sauna</li></ul>", {"Sauna"}), ("Unsere Therme mit Sauna", {"Sauna"}), ("Eine geräumige Sauna mit SPA-Areal dient zur Entspannung.", {"Sauna"}), ("Unser Hof | Pool & Sauna | Ferienwohnungen", {"Pool", "Sauna"}), ("Romantisches Holzchalet mit finnischer Sauna", {"Sauna"}), ("In Ihrer privaten Sauna-Oase kommen Sie in den Genuss von einer finnischen Sauna", {"Sauna"}), ("Bio-piscina (lunghezza 20m) con area relax • Sauna finlandese", {"Pool", "Sauna"}), ("Latsch & Umgebung | Freier Eintritt ins Aqua Forum | Anfragen oder buchen | Ferienwohnungen & Preise | Ausspannen und Wohlfühlen mitten im Grünen mit Pool und Sauna", {"Pool", "Sauna"}), ("Nur 5 Minuten zur Therme Meran. <h3>Ausstattung</h3><ul><li>WLAN</li><li>Sauna</li></ul>", {"Sauna"}), ("Umgebung | Wellness | Preise | Pool im Garten, Sauna im Keller", {"Pool", "Sauna"})): assert f(t) == soll, (t, f(t))
    assert f("Hotel mit Tennis, Minigolf, Hallenbad und Sauna", 0) == {"Pool", "Sauna"}; x = {}; A.merkmale("romantisches chalet mit finnischer sauna im garten", 6, x); assert "finnischer sauna im garten" in x[12]; x = {}; assert not A.merkmale("die sauna der therme meran", 6, x) & 4096 and "sauna der therme" in x[-12] and 12 not in x


def test_korrektur():
    assert not bits("Und mal ehrlich: Wer braucht schon Whirlpool und Sauna wenn der Gebirgsbach gleich neben dem Hof vorbeirauscht?") and bits("Ein Urlaub, ohne auf Annehmlichkeiten wie Sauna verzichten zu müssen") == {"Sauna"}
    k = next(iter(A.KORREKTUR)); F = A.Fertig({"z": {"1": ["https://" + k + "/", 0, 1], "2": ["https://x.it/", 0, 1]}, "e": {"1": [4096 | 512 | 32, 9, 0, A.FASSUNG, "https://" + k + "/"], "2": [4096, 9, 0, A.FASSUNG, "https://x.it/"]}}); assert F.hat(1) == (32, k) and F.hat(2) == (4096, "x.it")


def test_unklar():
    """Steht die Sauna nur in der Naehe des Bades im Ort, sagt die Seite "nicht sicher"."""
    f = lambda t: A.merkmale(A.text("<body>" + t + "</body>"), 6) & (4096 | A.UNSICHER)
    assert f("<h3>Sauna und Badespaß</h3><p>Die Erholung erleben unsere Gäste kostenlos im Aquaforum Latsch.</p>") == A.UNSICHER and f("In der Umgebung | Sauna | Reiten") == A.UNSICHER and f("Eintritt in die Sauna Cascade") == 0 and f("Balneum Sterzing | Unsere Sauna im Garten") == 4096


def test_gehoert_zum_haus():
    g = lambda n, u, titel, t="": A.gehoert(n, u, "<title>%s</title>" % titel, A.text("<body>" + t + "</body>"))
    for n, u, titel, t, soll in (("Ferienhaus Rosi", "https://www.vinschgau.net/", "Offizielle Website für Urlaub in Schlanders Laas im Vinschgau", "Hotels und mehr", 0), ("Ferienhaus Rosi", "https://www.vinschgau.net/x", "Vinschgau", "Ferienhaus Rosi in Laas", 1), ("Residence Rösch", "https://www.residence-roesch.it/", "Home", "Willkommen in der Residence Rösch", 1),
        ("Chalet Goyenhof – The View House", "https://www.chalet-goyenhof.com/", "", "", 1), ("Villa Anna", "https://www.hotel-laurin.it/", "Hotel Laurin", "Unser Hotel mit Pool", 0), ("Hotel Sonne", "https://www.hotel-sonne.it/", "Offizielle Website Hotel Sonne", "", 1), ("Haus am See", "https://www.x.it/", "Willkommen", "", 1), ("Gasthof Post", "https://www.tv-ort.it/", "Tourismusverein Ort", "Gasthof Post", 0)):
        assert bool(g(n, u, titel, t)) == bool(soll), (n, u)


def test_adressen():
    for u, soll in (("www.hotel-alpin.it", "http://www.hotel-alpin.it/"), ("https://www.müller-hof.it/de", "https://www.xn--mller-hof-q9a.it/de"), ("https://www.booking.com/hotel/x", ""), ("http://127.0.0.1/x", ""), ("javascript:alert(1)", ""), ("http://a:b@x.it", ""), ("https://hotel.it:8080/", ""), ("http://localhost", ""), ("https://de-de.facebook.com/h", ""), ("http://169.254.169.254/", ""), ("hotel", ""), ("https://www.suedtirol.info/x", ""), ("http://x.it/a; http://y.it", "http://x.it/a"), (None, "")):
        assert A.adresse(u).lower() == soll.lower(), (u, A.adresse(u), soll)


SEITEN = {
    "/": '<html lang="de"><body><p>%s</p><a href="/de/wellness">Wellness</a><a href="/ausstattung.html">Ausstattung</a><a href="/impressum">Impressum</a><a href="https://anders.example/spa">Spa</a><a href="/prospekt-sauna.pdf">Prospekt</a></body></html>' % ("Willkommen im Haus Sonnblick. " * 12),
    "/de/wellness": "<html><body>Unsere finnische Sauna und der Whirlpool</body></html>", "/ausstattung.html": "<html><body><li>Parkplatz</li><li>Waschmaschine</li></body></html>", "/zu": "<html><body>Sauna</body></html>", "/js": "<html><body><div id=app></div><script src=x></script></body></html>" + " " * 4100,
}
class S(http.server.BaseHTTPRequestHandler):
    robots, gesehen = "User-agent: *\nDisallow: /zu\n", []
    def log_message(s, *a): pass
    def do_GET(s):
        p = urllib.parse.urlsplit(s.path).path; S.gesehen.append((p, s.headers["User-Agent"]))
        if p == "/robots.txt": c, t, a = (200, S.robots, "text/plain") if S.robots is not None else (404, "", "text/plain")
        elif p == "/weg": s.send_response(302); s.send_header("Location", "https://www.booking.com/x"); s.end_headers(); return
        elif p == "/bild": c, t, a = 200, "sauna", "image/png"
        else: c, t, a = (200, SEITEN[p], "text/html; charset=utf-8") if p in SEITEN else (404, "weg", "text/html")
        b = t.encode("utf-8"); s.send_response(c); s.send_header("Content-Type", a); s.send_header("Content-Length", str(len(b))); s.end_headers(); s.wfile.write(b)


def test_lesen():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), S); threading.Thread(target=srv.serve_forever, daemon=True).start(); u = "http://127.0.0.1:%d" % srv.server_port; echt = A.adresse
    A.adresse = lambda x: x if str(x).startswith(u) else echt(x)          # nur fuer den Test: der eigene Rechner ist sonst gesperrt
    try:
        r = A.lies(u + "/", 3); w = {n for i, n in enumerate(N) if r["b"] & 1 << i}; assert w == {"Sauna", "Whirl", "Park", "Wasch"} and r["n"] == 3, (r, w)
        p = [x for x, _ in S.gesehen]; assert p == ["/robots.txt", "/", "/de/wellness", "/ausstattung.html"], p; assert all("NecroBull" in x for _, x in S.gesehen)
        for pfad, was in (("/zu", PermissionError), ("/js", ValueError), ("/weg", Exception), ("/bild", ValueError), ("/fehlt", Exception)):
            try: A.lies(u + pfad); raise AssertionError(pfad + " haette nicht gehen duerfen")
            except was as e: assert not isinstance(e, AssertionError), e
        assert not any("booking" in x for x, _ in S.gesehen); S.robots = None; assert A.lies(u + "/zu" if False else u + "/", 0)["n"] == 3; S.robots = "User-agent: NecroBull\nDisallow: /\n"
        try: A.lies(u + "/"); raise AssertionError("robots.txt missachtet")
        except PermissionError: pass
    finally: A.adresse = echt; srv.shutdown()


def test_zuordnen():
    L = [[46.67, 11.16, "Hotel Alpenhof", "http://alpenhof.it/", 0], [46.6705, 11.1605, "Residence Alpenblick", "http://blick.it/", 0], [46.69, 11.16, "Alpenhof", "http://weit.it/", 0]]; L = [q + [A.namen(q[2])] for q in L]
    assert A.finde(46.6701, 11.1601, "Alpenhof", L)[3] == "http://alpenhof.it/" and A.finde(46.6705, 11.1604, "Alpenblick Residence", L)[3] == "http://blick.it/" and A.finde(46.6702, 11.1602, "Hotel Sonne", L) is None and A.finde(46.71, 11.2, "Alpenhof", L) is None
    assert A.finde(46.6725, 11.16, "Villa Alpenhof", L) is None and A.finde(46.6745, 11.16, "Alpenhof", L)[3] == "http://alpenhof.it/"; assert A.namen("B&B Haus am See") == ({"see"}, {"p", "v"}) and A.namen("Residence") == ({"residence"}, {"r"})
    O = {"orte": [{"id": "meran", "r": "Südtirol", "p": [46.67, 11.16], "km": 8, "berg": 1}]}; H = {"meran": [[111, 1, "Alpenhof", "", 4.5, 90, 46.6701, 11.1601, "", 0, 0], [222, 1, "Haus Fremd", "", 4.5, 90, 46.67, 11.16, "", 0, 3]]}; V = {"meran": [["Villa Alpenblick", 0, 3, "Meran", 300, 46.6705, 11.1605]]}
    ST = {"adr": {"meran": {"t": 5, "l": [q[:5] for q in L]}}}; assert A.zuordnen(ST, O, H, V) == 2 and ST["z"]["111"][0] == "http://alpenhof.it/" and ST["z"]["222"][0] == "" and ST["z"][A.schluessel_v(V["meran"][0])][0] == "http://blick.it/"; assert A.zuordnen(ST, O, H, V) == 0
    echt = A.lies; A.lies = lambda u, art, s, name: {"b": 4096 if "alpenhof" in u else 1, "u": u, "n": 1}
    try: A.lesen(ST, O, H, V, 1000, time.monotonic() + 30)
    finally: A.lies = echt
    F = A.Fertig(ST); assert F.hat(111) == (4096, "alpenhof.it") and F.hat(222) == (None, "") and F.hat(A.schluessel_v(V["meran"][0])) == (1, "blick.it") and F.hat(999) == (None, "")
    A.lies = lambda *a: 1 / 0
    try: A.lesen(ST, O, H, V, 2000, time.monotonic() + 30); assert ST["e"]["111"][0] == 4096          # frisch gelesen: kein zweiter Besuch
    finally: A.lies = echt
    assert A.Fertig({"z": {"5": ["http://tourismus.it/", 0, 1]}, "e": {"5": [None, 9, 9, 2, "http://tourismus.it/", 1]}}).hat(5) == (None, "")          # falsche Adresse wird auch nicht verlinkt
    assert A.Fertig({"z": {"5": ["", 4097, 1]}}).hat(5) == (4097, "") and A.Fertig({"z": {"5": ["http://a.it/x\"y", 0, 1]}}).hat(5)[1] == ""


def test_alte_regeln():
    """Sind die Regeln neu, kommen die Haeuser in Suedtirol zuerst wieder dran, nicht erst nach dem Rest der Welt."""
    O = {"orte": [{"id": "rom", "r": "Italien", "p": [41.9, 12.5], "km": 8}, {"id": "meran", "r": "Südtirol", "p": [46.67, 11.16], "km": 8, "berg": 1}]}; H = {"rom": [[1, 1, "Roma", "", 4.5, 90, 41.9, 12.5, "", 0, 0]], "meran": [[2, 1, "Alpenhof", "", 4.5, 90, 46.67, 11.16, "", 0, 0]]}
    ST = {"z": {"1": ["http://roma.it/", 0, 5], "2": ["http://alpenhof.it/", 0, 5]}, "e": {"2": [1, 900, 0, A.FASSUNG - 1, "http://alpenhof.it/"]}}; echt, je, dran = A.lies, A.JE_LAUF, []; A.lies = lambda u, art, s, name: dran.append(u) or {"b": 4096, "u": u, "n": 1}; A.JE_LAUF = 1
    try: A.lesen(ST, O, H, {}, 1000, time.monotonic() + 30); assert dran == ["http://alpenhof.it/"] and ST["e"]["2"][0] == 4096; A.lesen(ST, O, H, {}, 1001, time.monotonic() + 30); assert dran[1:] == ["http://roma.it/"]
    finally: A.lies, A.JE_LAUF = echt, je


def test_vermittler():
    """Bei einem Vermittler wird nichts gelesen, die Adresse bleibt aber als Verweis."""
    O = {"orte": [{"id": "ahrntal", "r": "Südtirol", "p": [47, 12], "km": 8}]}; H = {"ahrntal": [[7, 1, "Berghütte Ahrntal", "", 4.5, 90, 47, 12, "", 0, 6]]}; ST = {"z": {"7": ["http://www.huetten.com/de/huette/x.html", 0, 5]}, "e": {"7": [4096, 900, 0, 1, "http://www.huetten.com/de/huette/x.html"]}}; echt = A.lies; A.lies = lambda *a: 1 / 0
    try: A.lesen(ST, O, H, {}, 1000, time.monotonic() + 30); assert ST["e"] == {} and A.Fertig(ST).hat(7) == (None, "www.huetten.com/de/huette/x.html")
    finally: A.lies = echt


def test_quellen():
    a = A.aus_odh({"Items": [{"Shortname": "Hof  X", "Latitude": 46.1, "Longitude": 11.2, "AccoDetail.de.Website": "http://hof-x.it"}, {"Shortname": "Ohne", "Latitude": 46.1, "Longitude": 11.2, "AccoDetail.de.Website": None}, {"Shortname": "Kaputt"}]}); assert a == [[46.1, 11.2, "Hof X", "http://hof-x.it/", 0]], a
    b = A.aus_osm({"elements": [{"type": "node", "lat": 47, "lon": 11, "tags": {"name": "H", "website": "https://h.at", "sauna": "yes", "swimming_pool": "indoor", "dog": "no"}}, {"type": "way", "center": {"lat": 47, "lon": 11}, "tags": {"name": "S", "sauna": "yes"}}, {"type": "node", "lat": 47, "lon": 11, "tags": {"name": "leer"}}]}); assert b == [[47, 11, "H", "https://h.at/", 4097], [47, 11, "S", "", 4096]], b


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); n += 1; print("ok", k)
    print("%d Tests bestanden" % n)
