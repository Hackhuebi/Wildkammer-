"""Startseite „Heute“, Anpassen, Zahlungserinnerung."""
import re
from flask import abort, jsonify, redirect, render_template_string, request, url_for

from db import Fehler, code
import druck
import erinnerung
import haltbar
import teile
import zahlen
from verkauf import GEMISCHT, KATEGORIEN, Verkauf, euro, wurst_code
from verkauf_web import FEHLERTEXT, TEXT_STATUS, kurz, vorlage_datei  # noqa: F401


def registrieren(g):
    app, d, vk, kontext = g.app, g.d, g.vk, g.kontext  # noqa: F841
    seite, zurueck, formular = g.seite, g.zurueck, g.formular  # noqa: F841

    @app.get("/")
    def heute():
        offen = vk.bestellungen("nicht_ausgeliefert")
        for b in offen:
            teile = [f"{z['menge'] - z['ausgeliefert']} × {z['produktname']}" for z in b["wurst"] if z["menge"] > z["ausgeliefert"]]
            teile += [f"{f['art']} {f['teil']}" for f in b["fleisch"] if not f["ausgeliefert"]]
            b["posten"] = ", ".join(teile)
        produkte = vk.produkte()
        knapp = [p for p in produkte if p["frei"] < g.KNAPP]
        schulden = sorted((k for k in vk.kunden() if k["offen_cent"] > 0), key=lambda k: -k["offen_cent"])
        im_lager = d.liste(status="lager")
        jetzt = d.uhr()
        tage = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
        bausteine = {
            "schnell": """<div class="schnellwahl">
  <a href="{{ url_for('etikett_von_hand') }}" class="haupt">{{ symbole.fleisch|safe }}<span>Etikett<br>drucken</span></a>
  <a href="{{ url_for('scan') }}">{{ symbole.scannen|safe }}<span>Tüte<br>scannen</span></a>
  <a href="{{ url_for('bestellung_neu') }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg><span>Neue<br>Bestellung</span></a>
</div>
""",
            "packliste": """{% if pliste %}<h2>Packliste</h2>
<a href="{{ url_for('packliste') }}" class="karte" style="display:block;text-decoration:none;color:inherit">
  <table class="knapp">
  {% for name, n in pwurst %}<tr><td class="umbruch">{{ name }}</td><td class="r"><b>{{ n }}</b></td></tr>{% endfor %}
  {% for name, n in pfleisch %}<tr><td class="umbruch">{{ name }}</td><td class="r"><b>{{ n }}</b> {{ 'Tüte' if n == 1 else 'Tüten' }}</td></tr>{% endfor %}
  </table>
  <p class="leise" style="margin:10px 0 0">Für {{ pliste|map(attribute='kunde')|join(', ') }} · <span style="color:var(--akzent);font-weight:650">Öffnen ›</span></p>
</a>{% endif %}
""",
            "hinweise": """{% if entwuerfe or alte or bald or knapp or faellig or vorbestellt %}<h2>Hinweise</h2>
<div class="karte" style="padding:4px 14px"><ul class="menue">
  {% if lieferbar %}<li><a href="{{ url_for('bestellungen', filter='vorbestellt') }}"><span class="marke">{{ lieferbar|length }}</span>
    <span>{{ 'Vorbestellung ist' if lieferbar|length == 1 else 'Vorbestellungen sind' }} jetzt lieferbar – umwandeln<br>
    <span class="leise" style="font-weight:400">{% for b in lieferbar %}{{ b.kunde }}{{ ', ' if not loop.last }}{% endfor %}</span></span></a></li>{% endif %}
  {% if vorbestellt|length > lieferbar|length %}<li><a href="{{ url_for('bestellungen', filter='vorbestellt') }}"><span class="marke">{{ vorbestellt|length - lieferbar|length }}</span>
    <span>{{ 'Vorbestellung wartet' if vorbestellt|length - lieferbar|length == 1 else 'Vorbestellungen warten' }} auf Ware<br>
    <span class="leise" style="font-weight:400">{% for b in vorbestellt if b.id not in lieferbar|map(attribute='id')|list %}{{ b.kunde }}{{ ', ' if not loop.last }}{% endfor %}</span></span></a></li>{% endif %}
  {% if faellig %}<li><a href="{{ url_for('erinnerung_seite') }}"><span class="marke warn">{{ faellig|length }}</span>
    <span>{{ 'Lieferung' if faellig|length == 1 else 'Lieferungen' }} seit über {{ erinnerung_tage }} Tagen unbezahlt<br>
    <span class="leise" style="font-weight:400">{% for b in faellig %}{{ b.kunde }}{{ ', ' if not loop.last }}{% endfor %}</span></span></a></li>{% endif %}
  {% if entwuerfe %}<li><a href="{{ url_for('bestand') }}"><span class="marke warn">{{ entwuerfe|length }}</span>
    <span>{{ 'Tüte' if entwuerfe|length == 1 else 'Tüten' }} nicht eingebucht<br><span class="leise" style="font-weight:400">Drucker hat einen Fehler gemeldet</span></span></a></li>{% endif %}
  {% if alte %}<li><a href="{{ url_for('haltbarkeit') }}"><span class="marke warn">{{ alte|length }}</span>
    <span>{{ 'Tüte' if alte|length == 1 else 'Tüten' }} über der Haltbarkeit<br><span class="leise" style="font-weight:400">zuerst: {{ alte[0].art }} {{ alte[0].teil }}, fällig seit {{ de(alte[0].bis) }}</span></span></a></li>
  {% elif bald %}<li><a href="{{ url_for('haltbarkeit') }}"><span class="marke">{{ bald|length }}</span>
    <span>{{ 'Tüte' if bald|length == 1 else 'Tüten' }} bald fällig<br><span class="leise" style="font-weight:400">zuerst: {{ bald[0].art }} {{ bald[0].teil }} bis {{ de(bald[0].bis) }}</span></span></a></li>{% endif %}
  {% if knapp %}<li><a href="{{ url_for('wurst') }}"><span class="marke warn">{{ knapp|length }}</span>
    <span>Wird knapp<br><span class="leise" style="font-weight:400">{% for p in knapp %}{{ p.name }} ({{ [p.frei, 0]|max }} frei){{ ', ' if not loop.last }}{% endfor %}</span></span></a></li>{% endif %}
</ul></div>{% endif %}
""",
            "zahlen": """<div class="karte zahlen" style="margin-top:22px">
  <div class="zahl"><b>{{ offen|length }}</b><span class="leise">Bestellungen zu liefern</span></div>
  <div class="zahl"><b>{{ euro(schulden|sum(attribute='offen_cent')) }}</b><span class="leise">noch zu kassieren</span></div>
  <div class="zahl"><b>{{ produkte|selectattr('kategorie', 'equalto', 'wurst')|sum(attribute='frei') }}</b><span class="leise">Wurst frei (Packungen)</span></div>
  <div class="zahl"><b>{{ produkte|selectattr('kategorie', 'equalto', 'honig')|sum(attribute='frei') }}</b><span class="leise">Honig frei (Gläser)</span></div>
  <div class="zahl"><b>{{ im_lager|length }}</b><span class="leise">Fleischtüten im Lager</span></div>
</div>
""",
            "zuliefern": """<h2>Zu liefern</h2>
{% if offen %}<div class="karte" style="padding:4px 14px"><ul class="menue">
  {% for b in offen[:8] %}<li><a href="{{ url_for('bestellung', oid=b.id) }}"><span style="min-width:0">{{ b.kunde }}
    <span class="leise" style="font-weight:400">#{{ b.id }}</span><br>
    <span class="leise" style="font-weight:400">{{ b.posten }}</span></span>
    <span class="rechts">{% if b.offen_cent %}<span class="marke">{{ euro(b.offen_cent) }}</span>{% else %}<span class="marke">bezahlt</span>{% endif %}</span></a></li>{% endfor %}
</ul></div>
{% if offen|length > 8 %}<p class="leise" style="margin:8px 4px"><a href="{{ url_for('bestellungen', filter='nicht_ausgeliefert') }}">Alle {{ offen|length }} anzeigen</a></p>{% endif %}
{% if not pliste %}<p><a class="knopf" href="{{ url_for('packliste', neu=1) }}">Packliste erstellen</a></p>{% endif %}
{% else %}<div class="karte"><p class="leise" style="margin:0">Alles ausgeliefert.</p></div>{% endif %}
""",
            "kassieren": """{% if schulden %}<h2>Noch zu kassieren</h2>
<div class="karte rollbar"><table class="knapp">
{% for k in schulden[:8] %}<tr><td class="umbruch"><a href="{{ url_for('kunde', kid=k.id) }}">{{ k.name }}</a></td>
  <td class="zahl">{{ euro(k.offen_cent) }}</td></tr>{% endfor %}
</table></div>
{% if schulden|length > 8 %}<p class="leise" style="margin:8px 4px"><a href="{{ url_for('bestellungen', filter='unbezahlt') }}">Alle unbezahlten Bestellungen</a></p>{% endif %}{% endif %}
""",
            "neu": """<p><a class="knopf" href="{{ url_for('bestellung_neu') }}" style="margin-top:20px">Neue Bestellung</a></p>""",
            "notizen": """{% if notizen %}<h2>Notizen</h2>{% include "verkauf/_notizen.html" %}
<p class="leise" style="margin:8px 4px"><a href="{{ url_for('notizen') }}">Alle Notizen und neue Notiz ›</a></p>{% endif %}
""",
        }
        vorlage = ('<p class="leise" style="margin:-4px 4px 14px">{{ datum_text }}</p>'
                   + "".join(bausteine[k] for k in _startseite()[0])
                   + """<p class="leise" style="text-align:center;margin-top:18px"><a href="{{ url_for('startseite_anpassen') }}">Startseite anpassen</a></p>""")
        pliste, pwurst, pfleisch = g._packliste(vk.packliste_ids())
        haltbar_lage = haltbar.Haltbarkeit(vk).lager(d.uhr().date())
        erinnerung_tage = int(vk.einstellung("erinnerung_tage") or 0)
        return seite(vorlage, "Heute", faellig=vk.ueberfaellig(erinnerung_tage) if erinnerung_tage else [],
                     erinnerung_tage=erinnerung_tage, notizen=vk.vormerkungen(anzahl=5), notiz_zurueck="heute", pliste=pliste, pwurst=pwurst, pfleisch=pfleisch, offen=offen, produkte=produkte, knapp=knapp, schulden=schulden,
                     im_lager=im_lager, entwuerfe=d.entwuerfe(), alte=haltbar_lage[0], bald=haltbar_lage[1], vorbestellt=vk.bestellungen("vorbestellt"), lieferbar=vk.lieferbare_vorbestellungen(),
                     datum_text=f"{tage[jetzt.weekday()]}, {jetzt:%d.%m.%Y}")

    STARTSEITE = [("schnell", "Schnellwahl (Etikett, Scannen, Bestellung)"), ("packliste", "Packliste"), ("hinweise", "Hinweise"), ("zahlen", "Kennzahlen"),
                  ("zuliefern", "Zu liefern"), ("kassieren", "Noch zu kassieren"), ("neu", "Knopf „Neue Bestellung“"),
                  ("notizen", "Notizen")]

    def _startseite():
        """(sichtbare Bausteine in Reihenfolge, ausgeblendete)"""
        alle = [k for k, _ in STARTSEITE]
        reihe = [k for k in vk.einstellung("heute_reihenfolge").split(",") if k in alle]
        neu = [k for k in alle if k not in reihe]
        reihe = (["schnell"] if "schnell" in neu else []) + reihe + [k for k in neu if k != "schnell"]
        aus = {k for k in vk.einstellung("heute_aus").split(",") if k in alle}
        return [k for k in reihe if k not in aus], aus, reihe

    @app.route("/heute/anpassen", methods=["GET", "POST"])
    def startseite_anpassen():
        _, aus, reihe = _startseite()
        if request.method == "POST":
            k, tun = request.form.get("baustein"), request.form.get("tun")
            if k in reihe:
                i = reihe.index(k)
                if tun == "hoch" and i > 0:
                    reihe[i - 1], reihe[i] = reihe[i], reihe[i - 1]
                elif tun == "runter" and i < len(reihe) - 1:
                    reihe[i + 1], reihe[i] = reihe[i], reihe[i + 1]
                elif tun == "umschalten":
                    aus ^= {k}
            if tun == "zuruecksetzen":
                reihe, aus = [k for k, _ in STARTSEITE], set()
            vk.einstellung_setzen("heute_reihenfolge", ",".join(reihe))
            vk.einstellung_setzen("heute_aus", ",".join(sorted(aus)))
            return redirect(url_for("startseite_anpassen"), 303)
        namen = dict(STARTSEITE)
        vorlage = vorlage_datei("verkauf/start_startseite_anpassen.html")
        return seite(vorlage, "Startseite", reihe=reihe, aus=aus, bausteinnamen=namen)

    # ======================= Zahlungserinnerung =======================
    @app.route("/erinnerung", methods=["GET", "POST"])
    def erinnerung_seite():
        import erinnerung
        f = request.form
        if request.method == "POST":
            if f.get("aktion") == "test":
                ziel = f.get("ziel") or vk.einstellung("erinnerung_ziel")
                try:
                    liste = vk.ueberfaellig()
                    erinnerung.senden(ziel, "Wildkammer: Test",
                                      erinnerung.text(liste) if liste else "So sieht die Zahlungserinnerung aus.")
                except Exception as fehler:
                    return redirect(url_for("erinnerung_seite", m=f"Nicht gesendet: {fehler}", f=1), 303)
                return redirect(url_for("erinnerung_seite", m="Test-Nachricht gesendet."), 303)
            try:
                tage = max(0, min(60, int(f.get("tage") or 0)))
            except ValueError:
                return redirect(url_for("erinnerung_seite", m="Bitte eine Zahl bei Tage eingeben.", f=1), 303)
            uhrzeit = f.get("uhrzeit") or "18:00"
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", uhrzeit):
                return redirect(url_for("erinnerung_seite", m="Uhrzeit ungültig.", f=1), 303)
            vk.einstellung_setzen("erinnerung_tage", tage)
            vk.einstellung_setzen("erinnerung_uhrzeit", uhrzeit)
            vk.einstellung_setzen("erinnerung_ziel", (f.get("ziel") or "").strip())
            paypal = (f.get("paypal") or "").strip()
            # Auch ein ganzer Link wird angenommen: https://paypal.me/name → name
            paypal = re.sub(r"^(https?://)?(www\.)?paypal\.me/", "", paypal).strip("/").split("/")[0]
            if paypal and not re.fullmatch(r"[A-Za-z0-9._-]{1,40}", paypal):
                return redirect(url_for("erinnerung_seite", m="PayPal-Name ungültig.", f=1), 303)
            vk.einstellung_setzen("paypal", paypal)
            # nach einer Änderung darf heute noch einmal erinnert werden
            vk.einstellung_setzen("erinnerung_zuletzt", "")
            return redirect(url_for("erinnerung_seite", m="Gespeichert."), 303)
        try:
            handys, handy_fehler = erinnerung.geraete(), ""
        except Exception as fehler:
            handys, handy_fehler = [], str(fehler)
        tage = int(vk.einstellung("erinnerung_tage") or 0)
        vorlage = vorlage_datei("verkauf/start_erinnerung_seite.html")
        return seite(vorlage, "Zahlungen", paypal=vk.einstellung("paypal"), tage=tage, uhrzeit=vk.einstellung("erinnerung_uhrzeit"),
                     ziel=vk.einstellung("erinnerung_ziel"), handys=handys, handy_fehler=handy_fehler,
                     faellig=vk.ueberfaellig() if tage else [])

    # ======================= Auswertung =======================

