"""Weboberfläche und Schnittstelle der Wildkammer."""
import csv
import hmac
import json
import io
import os
import time
import threading
import re
import tempfile
from collections import defaultdict
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlparse

from flask import Flask, Response, abort, jsonify, make_response, redirect, render_template_string, request, url_for

import bilder
import druck
import zugang
from verkauf import ist_rohware
import etikett_hand
import textetikett
import kategorien
import haltbar
import teile
import zahlen
from db import Datenbank, Fehler, code

def _version():
    try:
        with open(os.path.join(os.path.dirname(__file__), "..", "config.yaml"), encoding="utf-8") as f:
            return re.search(r'version:\s*"([^"]+)"', f.read()).group(1)
    except (OSError, AttributeError):
        return ""


VERSION = _version()

STIL = """
:root { color-scheme: light dark;
  --grund:#f4f5f0; --flaeche:#ffffff; --flaeche2:#ecefe6; --text:#1b1f18; --leise:#5f675a; --linie:#dfe3d7;
  --akzent:#4d7a2a; --akzent-hell:#e7f0dc; --akzent-text:#fff; --knopf:#4d7a2a; --knopf-text:#fff; --warn:#c2462a; --warn-hell:#fbe6df; --warn-text:#fff;
  --gut:#4d7a2a; --hinweis:#b9801a; --gelb-hell:#f8ecd2;
  --schatten:0 1px 2px rgba(30,30,20,.05), 0 6px 18px rgba(30,30,20,.06); --rund:20px; --leiste:64px;
  --titel:"Bricolage", "Inter", -apple-system, "Segoe UI", system-ui, sans-serif; }
@media (prefers-color-scheme: dark) { :root {
  --grund:#111310; --flaeche:#1a1d19; --flaeche2:#232721; --text:#eceee8; --leise:#a3ab9e; --linie:#2a2f28;
  --akzent:#a7c77f; --akzent-hell:rgba(167,199,127,.16); --akzent-text:#10140d; --knopf:#a7c77f; --knopf-text:#10140d;
  --warn:#f4917a; --warn-hell:rgba(240,122,90,.16); --warn-text:#1a0e0a;
  --gut:#a7c77f; --hinweis:#e8b04b; --gelb-hell:rgba(232,176,75,.16);
  --schatten:none; } }
* { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
html { -webkit-text-size-adjust:100%; }
body { margin:0; background:var(--grund); color:var(--text);
  font:16px/1.45 "Inter", -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, system-ui, sans-serif;
  font-feature-settings:"tnum" 0; }
main { max-width:760px; margin:0 auto; padding:8px 18px calc(var(--leiste) + 24px + env(safe-area-inset-bottom)); }
header.kopf { position:sticky; top:0; z-index:5; margin:0 -16px 8px; padding:14px 16px 10px;
  background:var(--grund); }
header.kopf h1 { font-family:var(--titel); font-size:2.15rem; line-height:1.05; letter-spacing:-.02em; margin:0; font-weight:700; }
a { color:var(--akzent); text-underline-offset:3px; }
h2 { font-family:var(--titel); font-size:1.28rem; letter-spacing:-.01em; color:var(--text); font-weight:700; margin:28px 2px 10px; }
h3.gruppe, .gruppe-titel { font-size:.8rem; text-transform:uppercase; letter-spacing:.05em; color:var(--leise); font-weight:600; margin:20px 4px 8px; }
.karte { background:var(--flaeche); border:1px solid var(--linie); border-radius:var(--rund); padding:16px; box-shadow:var(--schatten); }
.karte + .karte { margin-top:10px; }
.zahlen { display:grid; grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); gap:18px 24px; }
.zahlen .zahl b { display:block; font-family:var(--titel); font-size:1.9rem; line-height:1.1; letter-spacing:-.02em; font-variant-numeric:tabular-nums; }
.leise { color:var(--leise); font-size:.88rem; }
.rollbar { overflow-x:auto; -webkit-overflow-scrolling:touch; }
.karte.rollbar { padding:4px 12px; }
table { border-collapse:collapse; width:100%; font-variant-numeric:tabular-nums; }
th,td { padding:11px 8px; border-bottom:1px solid var(--linie); text-align:left; white-space:nowrap; vertical-align:middle; }
tr:last-child > td { border-bottom:0; }
th { font-size:.75rem; text-transform:uppercase; letter-spacing:.05em; color:var(--leise); font-weight:700; }
td.r,th.r { text-align:right; }
form.filter { display:flex; gap:10px; flex-wrap:wrap; align-items:end; }
label { display:flex; flex-direction:column; gap:4px; font-size:.82rem; font-weight:600; color:var(--leise); }
/* 16px verhindert, dass das iPhone beim Antippen eines Feldes hineinzoomt. */
select,input,textarea { font:16px/1.3 inherit; font-family:inherit; font-weight:400; padding:10px 12px; min-height:44px;
  border:1px solid var(--linie); border-radius:12px; background:var(--flaeche2); color:var(--text); min-width:0; }
select:focus,input:focus,textarea:focus { outline:2px solid var(--akzent); outline-offset:0; border-color:transparent; }
button, a.knopf { font:inherit; font-weight:600; min-height:44px; padding:10px 16px; border-radius:16px; cursor:pointer;
  border:1px solid var(--knopf); background:var(--knopf); color:var(--knopf-text); touch-action:manipulation;
  transition:transform .08s ease, opacity .08s ease; }
button:active, a.knopf:active { transform:scale(.97); opacity:.85; }
button:disabled { opacity:.4; }
button.neben { background:var(--flaeche2); border-color:var(--linie); color:var(--text); }
button.gross { width:100%; min-height:56px; padding:15px; font-size:1.08rem; border-radius:18px; }
.meldung { padding:13px 16px; border-radius:16px; margin:4px 0 14px; background:var(--akzent-hell); color:var(--text); font-weight:500; }
.meldung.fehler { background:var(--warn-hell); }
.etikett { font-family:var(--titel); font-size:1.75rem; font-weight:700; letter-spacing:-.02em; margin:0; }
.zurueck { display:inline-flex; align-items:center; gap:6px; font-weight:650; text-decoration:none;
  padding:8px 0; margin-bottom:4px; }
.zurueck svg, .eimer svg { width:20px; height:20px; display:block; }
.eimer { display:inline-flex; padding:11px; margin:-11px; border-radius:10px; color:var(--warn); }
button.gefahr { background:var(--warn); border-color:var(--warn); color:var(--warn-text); }
.zeile { display:flex; gap:10px; margin-top:16px; flex-wrap:wrap; }
.zeile > * { flex:1; min-width:130px; }
a.knopf { display:flex; align-items:center; justify-content:center; text-decoration:none; padding:15px; min-height:56px;
  font-size:1.08rem; background:var(--flaeche); border-color:var(--linie); color:var(--text); border-radius:18px; }
td.aktion { width:1%; text-align:center; padding-right:2px; }
/* Leiste unten wie bei iPhone-Apps */
/* Leiste unten: fest am unteren Rand, deckend – nichts scheint durch. */
.reiter a { gap:8px; }
.reiter .marke-zahl { min-width:22px; height:22px; padding:0 7px; border-radius:11px; background:var(--akzent); color:var(--knopf-text);
  font-size:13px; line-height:22px; text-align:center; }
nav.leiste { position:fixed; left:0; right:0; bottom:0; z-index:10; display:flex; justify-content:center;
  background:var(--flaeche); border-top:1px solid var(--linie);
  padding:6px 4px calc(6px + env(safe-area-inset-bottom)); }
nav.leiste a { flex:1; max-width:120px; min-height:52px; display:flex; flex-direction:column; align-items:center; gap:3px; position:relative;
  justify-content:center; text-decoration:none; color:var(--leise); font-size:.69rem; font-weight:600; border-radius:14px; }
nav.leiste a svg { width:24px; height:24px; }
nav.leiste .zaehler { position:absolute; top:6px; left:calc(50% + 6px); min-width:18px; height:18px; padding:0 5px; border-radius:9px;
  background:#f07a5a; color:#1a0e0a; font-size:.68rem; font-weight:700; display:flex; align-items:center; justify-content:center; }
nav.leiste a.an { color:var(--akzent); }
nav.leiste a:active { background:var(--flaeche2); }
input[type=checkbox], input[type=radio] { width:22px; height:22px; min-height:0; padding:0; accent-color:var(--akzent); flex:none; }
td a, .umbruch a { text-decoration:none; font-weight:650; }
details summary { min-height:44px; display:flex; align-items:center; }
/* Auswahl zum Antippen: Radioknöpfe als Chips, funktioniert auch ohne JavaScript. */
.wahl { display:flex; flex-wrap:wrap; gap:8px; margin:6px 0 10px; }
.wahl label { position:relative; flex-direction:row; display:inline-flex; align-items:center; min-height:40px; padding:0 16px; border-radius:999px;
  border:1px solid var(--linie); background:transparent; color:var(--text); font-size:.95rem; font-weight:600; cursor:pointer;
  -webkit-tap-highlight-color:transparent; }
.wahl input { position:absolute; opacity:0; width:1px; height:1px; pointer-events:none; }
.wahl label:has(input:checked) { background:var(--text); border-color:var(--text); color:var(--grund); font-weight:700; }
.wahl label:has(input:focus-visible) { outline:2px solid var(--akzent); outline-offset:2px; }
ol.schritte { margin:0; padding-left:1.3em; } ol.schritte li { margin:10px 0; line-height:1.45; }
ul.beispiele { margin:0; padding-left:1.1em; } ul.beispiele li { margin:6px 0; }
.mono { font-family:ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size:.92em; }
.kategorien { display:grid; grid-template-columns:repeat(auto-fill, minmax(104px, 1fr)); gap:8px; margin:4px 0 6px; }
.kategorien .kat { display:flex; flex-direction:column; gap:1px; min-height:76px; padding:10px 10px 10px 12px; border-radius:16px; box-sizing:border-box;
  text-decoration:none; color:var(--text); background:var(--flaeche); border:1px solid var(--linie); }
.kategorien .kat b { font-family:var(--titel); font-size:1.55rem; line-height:1.05; font-variant-numeric:tabular-nums; }
.kategorien .kat span { font-weight:600; font-size:.9rem; line-height:1.2; hyphens:auto; -webkit-hyphens:auto; overflow-wrap:anywhere; }
.kategorien .kat small { font-size:.78rem; color:var(--leise); }
.kategorien .kat.an { background:var(--knopf); border-color:var(--knopf); color:var(--knopf-text); }
.kategorien .kat.an small { color:inherit; opacity:.8; }
.haltbar-balken { display:block; text-decoration:none; color:inherit; }
.haltbar-balken .kopfzeile { display:flex; justify-content:space-between; align-items:baseline; }
.haltbar-balken .balken { display:flex; gap:3px; height:12px; border-radius:6px; overflow:hidden; margin:12px 0; }
.haltbar-balken .balken span { min-width:6px; }
.haltbar-balken .legende { display:flex; flex-wrap:wrap; gap:6px 18px; font-size:.88rem; }
.haltbar-balken .legende span { display:flex; align-items:center; gap:6px; }
.haltbar-balken .legende i { width:8px; height:8px; border-radius:4px; display:inline-block; }
.haltbar-kacheln { display:grid; grid-template-columns:repeat(3, 1fr); gap:8px; text-decoration:none; color:inherit; padding:12px; }
.haltbar-kacheln .kachel { display:flex; flex-direction:column; align-items:center; gap:2px; padding:10px 4px; border-radius:12px;
  background:var(--flaeche2); text-align:center; }
.haltbar-kacheln .kachel b { font-size:1.6rem; line-height:1.1; font-variant-numeric:tabular-nums; }
.haltbar-kacheln .kachel span { font-size:.85rem; color:var(--leise); }
.haltbar-kacheln .rot { background:var(--warn-hell); } .haltbar-kacheln .rot b { color:var(--warn); }
.haltbar-kacheln .gelb { background:rgba(230, 167, 30, .16); } .haltbar-kacheln .gelb b { color:#e0a21f; }
.haltbar-kacheln .gruen b { color:var(--akzent); }
.haltbar-kacheln .kachel-pfeil { grid-column:1 / -1; text-align:right; font-size:.9rem; margin-top:-2px; }
.haltbar { margin:6px 0 12px; padding:10px 12px; border-radius:12px; background:var(--flaeche2); }
.haltbar.warn { background:var(--warn-hell); }
.haltbar.warn b { color:var(--warn); }
.haltbar summary { display:flex; flex-wrap:wrap; justify-content:space-between; gap:4px 10px; cursor:pointer; list-style:none; }
.haltbar summary::-webkit-details-marker { display:none; }
.haltbar .schnell { display:flex; flex-wrap:wrap; gap:6px; }
.haltbar .schnell button { flex:1 1 0; min-width:0; min-height:44px; padding:6px 4px; font-size:1.05rem; }
.modus-ok { background:var(--akzent-hell); border-color:transparent; } .modus-warn { background:var(--warn-hell); border-color:transparent; }
.modus-gross { font-size:1.6rem; font-weight:800; margin:0; letter-spacing:-.01em; }
.modus-ok .modus-gross { color:var(--akzent); } .modus-warn .modus-gross { color:var(--warn); }
.modus-leiste { display:flex; align-items:center; justify-content:space-between; gap:10px; margin:0 0 12px; padding:10px 14px;
  border-radius:14px; background:var(--akzent-hell); color:var(--text); }
.modus-leiste button { min-height:36px; padding:6px 16px; }
.feldname { font-size:.82rem; font-weight:600; color:var(--leise); margin:14px 0 0; }
.preiszeile { margin:6px 0 0 32px; font-size:.9rem; }
.marke { display:inline-block; padding:2px 9px; border-radius:999px; font-size:.75rem; font-weight:600;
  background:var(--akzent-hell); color:var(--akzent); vertical-align:middle; }
.marke.warn { background:var(--warn-hell); color:var(--warn); }
ul.menue { list-style:none; margin:0; padding:0; }
ul.menue li + li { border-top:1px solid var(--linie); }
ul.menue a { display:flex; align-items:center; gap:14px; padding:14px 4px; text-decoration:none; color:var(--text); font-weight:600; }
ul.menue a svg { width:24px; height:24px; color:var(--akzent); flex:none; }
/* Zahl vorne in Listen (Hinweise auf „Heute“): großes Kästchen wie im Entwurf A */
ul.menue a > .marke:first-child { flex:none; width:40px; height:40px; padding:0; border-radius:12px; display:flex; align-items:center;
  justify-content:center; font-family:var(--titel); font-size:1.15rem; font-weight:700; background:var(--flaeche2); color:var(--text); }
ul.menue a > .marke.warn:first-child { background:var(--warn-hell); color:var(--warn); }
button.laeuft { opacity:.75; cursor:progress; }
.kreisel { display:inline-block; width:1em; height:1em; margin-right:.5em; vertical-align:-.15em; border-radius:50%;
  border:2.5px solid currentColor; border-right-color:transparent; animation:kreisel .7s linear infinite; }
@keyframes kreisel { to { transform:rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .kreisel { animation-duration:2s; } }
.toast { position:fixed; left:16px; right:16px; bottom:calc(var(--leiste) + 18px + env(safe-area-inset-bottom)); z-index:20;
  max-width:520px; margin:0 auto; padding:14px 16px; border-radius:16px; background:var(--knopf); color:var(--knopf-text);
  font-weight:600; box-shadow:0 8px 24px rgba(0,0,0,.35); transition:opacity .5s, transform .5s; }
.toast.weg { opacity:0; transform:translateY(10px); }
button:active:not(:disabled), a.knopf:active { transform:scale(.97); }
.schnellwahl { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:10px; margin:4px 0 6px; }
.schnellwahl a { min-height:92px; padding:14px 12px; border-radius:18px; display:flex; flex-direction:column; justify-content:space-between;
  text-decoration:none; font-weight:600; font-size:.9rem; line-height:1.2; background:var(--flaeche); border:1px solid var(--linie); color:var(--text); }
.schnellwahl a svg { width:24px; height:24px; color:var(--akzent); }
.schnellwahl a.haupt { background:var(--knopf); border-color:var(--knopf); color:var(--knopf-text); }
.schnellwahl a.haupt svg { color:currentColor; }
.schnellwahl a:active { transform:scale(.97); }
ul.menue a > b.gross, .gross-zahl { font-family:var(--titel); font-size:1.4rem; font-weight:700; font-variant-numeric:tabular-nums; }
ul.menue a::after { content:"›"; margin-left:auto; color:var(--leise); font-size:1.4rem; line-height:1; }
/* Beträge rechtsbündig untereinander, Pfeil dahinter */
ul.menue a > .rechts { margin-left:auto; flex:none; text-align:right; }
ul.menue a:has(> .rechts)::after { margin-left:8px; }
"""

PFEIL = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" '
    'stroke-linejoin="round" aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6"/></svg>'
)
EIMER = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3M6.5 7l1 13h9l1-13M10 11v5M14 11v5"/></svg>'
)

def _symbol(pfad):
    return ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{pfad}</svg>')


AUSLAGER_MINUTEN = 15

SYMBOLE = {
    "fleisch": _symbol('<path d="M15.5 4.5c3 1.2 4.6 4.6 3.4 7.6-1.4 3.6-5.6 7.4-9.6 7.4-3.2 0-5.3-2.3-5.3-5 0-3.6 3.3-5 5.2-6.9 1.9-1.9 3.4-4.1 6.3-3.1z"/><circle cx="14" cy="9.5" r="1.6"/>'),
    # Regal mit Wurst und Honigglas
    "wurst": _symbol('<path d="M4 9.5 5.6 4h12.8L20 9.5"/><path d="M4 9.5a2 2 0 0 0 4 0 2 2 0 0 0 4 0 2 2 0 0 0 4 0 2 2 0 0 0 4 0"/><path d="M5.5 12v8h13v-8"/><path d="M10 20v-4.5h4V20"/>'),
    "bestellungen": _symbol('<rect x="5" y="3.5" width="14" height="17" rx="2.5"/><path d="M9 8h6M9 12h6M9 16h3.5"/>'),
    "packliste": _symbol('<path d="M3.5 8 12 4l8.5 4v8L12 20l-8.5-4z"/><path d="M3.5 8 12 12l8.5-4M12 12v8"/>'),
    "heute": _symbol('<path d="M4 10.5 12 4l8 6.5V19a1.5 1.5 0 0 1-1.5 1.5h-4v-6h-5v6h-4A1.5 1.5 0 0 1 4 19z"/>'),
    "mehr": _symbol('<circle cx="5.5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="18.5" cy="12" r="1.3"/>'),
    "kunden": _symbol('<circle cx="9" cy="8.5" r="3.2"/><path d="M3.5 19c.6-3.2 2.8-5 5.5-5s4.9 1.8 5.5 5"/><path d="M15.5 5.6a3 3 0 0 1 0 5.8M17.5 14.4c1.7.6 2.7 2.2 3 4.6"/>'),
    "scannen": _symbol('<path d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16"/><path d="M8 9v6M11 9v6M14 9v6M17 9v6"/>'),
    "auswertung": _symbol('<path d="M4 20h16"/><rect x="5.5" y="12" width="3" height="6" rx=".8"/><rect x="10.5" y="7" width="3" height="11" rx=".8"/><rect x="15.5" y="9.5" width="3" height="8.5" rx=".8"/>'),
    "mikro": _symbol('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/>'),
    "glocke": _symbol('<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>'),
    "preise": _symbol('<path d="M3.5 12.5 11 5h7.5v7.5L11 20z"/><circle cx="15" cy="9" r="1.4"/>'),
    "uhr": _symbol('<circle cx="12" cy="13" r="8"/><path d="M12 9v4.5l3 2M9.5 2.5h5"/>'),
    "text": _symbol('<rect x="3" y="5.5" width="18" height="13" rx="2.5"/><path d="M8.5 9.5h7M12 9.5v5.5"/>'),
    "bild": _symbol('<rect x="3.5" y="5" width="17" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m4 17 5-4.5 3.5 3 3-2.5L20 17"/>'),
    "sicherung": _symbol('<path d="M12 3.5 5 6v5.5c0 4.2 3 7.6 7 9 4-1.4 7-4.8 7-9V6z"/><path d="m9 12 2.2 2.2L15.5 10"/>'),
}

# Welcher Reiter unten leuchtet: nach dem ersten Pfadteil.
BEREICH = {"": "heute", "heute": "heute", "fleisch": "fleisch", "s": "fleisch", "wurst": "wurst", "w": "wurst", "preise": "mehr",
           "bestellungen": "bestellungen", "packliste": "bestellungen",
           "kunden": "mehr", "auswertung": "mehr", "teilstuecke": "mehr", "etikett": "fleisch", "scan": "mehr", "sicherung": "mehr", "zugang": "mehr", "bilder": "mehr", "text": "mehr", "haltbarkeit": "fleisch", "wiegen": "fleisch", "mehr": "mehr"}

RAHMEN = """<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#f4f5f0" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#111310" media="(prefers-color-scheme: dark)">
<link rel="preload" href="{{ url_for('static', filename='inter.woff') }}" as="font" type="font/woff" crossorigin>
<link rel="preload" href="{{ url_for('static', filename='bricolage.woff') }}" as="font" type="font/woff" crossorigin>
<style>@font-face{font-family:"Inter";font-weight:400 700;font-display:optional;src:url("{{ url_for('static', filename='inter.woff') }}") format("woff")}
@font-face{font-family:"Bricolage";font-weight:500 800;font-display:optional;src:url("{{ url_for('static', filename='bricolage.woff') }}") format("woff")}</style>
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="format-detection" content="telephone=no">
<title>{{ titel }}</title>
<style>{{ stil|safe }}</style></head><body><main>
{% set bereich = bereich_von(request.path) %}
<header class="kopf"><h1>{{ 'Fleisch' if titel == 'Wildkammer' else titel }}</h1></header>
<nav class="leiste" aria-label="Hauptmenü">
{% for ziel, schluessel, name in [('heute','heute','Heute'),('bestand','fleisch','Fleisch'),('wurst','wurst','Laden'),('bestellungen','bestellungen','Bestellungen'),('mehr','mehr','Mehr')] %}
<a href="{{ url_for(ziel) }}" class="{{ 'an' if bereich == schluessel }}" {{ 'aria-current=page' if bereich == schluessel }}>{{ symbole[schluessel]|safe }}{{ name }}{% if schluessel == 'bestellungen' %}{% set n = offene_zahl() %}{% if n %}<span class="zaehler" aria-label="{{ n }} offen">{{ n }}</span>{% endif %}{% endif %}</a>{% endfor %}
</nav>
{% if meldung %}<div class="meldung {{ 'fehler' if fehler }}" role="status">{{ meldung }}</div>{% endif %}
"""
# Rückfragen stehen als Text in data-frage, nicht im JavaScript: So bricht kein Apostroph im Namen den Knopf.
ENDE = """</main><script>
/* iPhone (Home-Assistant-App): Ändert sich die Seitenhöhe nach dem Laden, z. B. durch nachgeladene Schriften,
   merkt der eingebettete Rahmen das nicht und lässt sich nicht scrollen. Danach einmal neu vermessen lassen. */
(function () {
  function neuVermessen() {
    var h = document.documentElement;
    h.style.minHeight = (h.scrollHeight + 1) + "px";
    requestAnimationFrame(function () { h.style.minHeight = ""; });
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(neuVermessen);
  window.addEventListener("load", neuVermessen);
  window.addEventListener("pageshow", function (e) { if (e.persisted) neuVermessen(); });
})();
document.addEventListener("submit", function (e) {
  var k = e.submitter, f = (k && k.dataset.frage) || e.target.dataset.frage;
  if (f && !confirm(f)) e.preventDefault();
}, true);
/* Sofortige Rückmeldung beim Abschicken: Knopf gesperrt mit „Druckt …“/„Speichert …“, kurzes Vibrieren,
   und ein zweites Tippen schickt nichts mehr ab (der Server prüft das zusätzlich über _einmal). */
(function () {
  function kennung() {
    return (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : Date.now() + "-" + Math.random().toString(36).slice(2);
  }
  function versehen() {
    document.querySelectorAll('form[method="post"], form[method="POST"]').forEach(function (f) {
      if (f.dataset.einmal === "aus") return;
      var feld = f.querySelector('input[name="_einmal"]');
      if (!feld) { feld = document.createElement("input"); feld.type = "hidden"; feld.name = "_einmal"; f.appendChild(feld); }
      feld.value = kennung();
      delete f.dataset.laeuft;
      f.querySelectorAll("button.laeuft").forEach(function (b) {
        b.classList.remove("laeuft"); b.disabled = false; if (b.dataset.text) b.innerHTML = b.dataset.text;
      });
    });
  }
  var schalter = document.createElement("label"), kasten = document.createElement("input");
  kasten.type = "checkbox"; kasten.setAttribute("switch", ""); schalter.appendChild(kasten);
  schalter.style.cssText = "position:fixed;left:-99px;width:1px;height:1px;overflow:hidden;opacity:0";
  schalter.setAttribute("aria-hidden", "true");
  function ruckeln() {
    try { if (navigator.vibrate) { navigator.vibrate(18); return; } } catch (x) {}
    try { if (!schalter.isConnected) document.body.appendChild(schalter); schalter.click(); } catch (x) {}   /* iPhone */
  }
  document.addEventListener("submit", function (e) {
    var f = e.target;
    if (e.defaultPrevented || f.dataset.einmal === "aus" || !/post/i.test(f.method)) return;
    if (f.dataset.laeuft || (e.submitter && e.submitter.dataset.warte)) { e.preventDefault(); return; }
    f.dataset.laeuft = "1";
    ruckeln();
    var k = e.submitter;
    if (k && k.tagName === "BUTTON") {
      var wort = /druck/i.test(k.textContent) ? "Druckt …" : /speicher|buch|lager|ausliefer|bezahl/i.test(k.textContent) ? "Einen Moment …" : "";
      if (k.name) { var h = document.createElement("input"); h.type = "hidden"; h.name = k.name; h.value = k.value; f.appendChild(h); }
      k.dataset.text = k.innerHTML;
      setTimeout(function () {
        k.classList.add("laeuft"); k.disabled = true;
        if (wort) k.innerHTML = '<span class="kreisel" aria-hidden="true"></span>' + wort;
      }, 0);
    }
  });
  versehen();
  window.addEventListener("pageshow", function (e) { if (e.persisted) versehen(); });
  /* Erfolgsmeldung zusätzlich unten einblenden – oben sieht man sie nach langem Scrollen sonst nicht */
  var m = document.querySelector(".meldung:not(.fehler)");
  if (m && m.textContent.trim()) {
    var t = document.createElement("div"); t.className = "toast"; t.setAttribute("role", "status");
    t.textContent = "✓ " + m.textContent.trim(); document.body.appendChild(t);
    /* Kurz nach einer erledigten Aktion: Knöpfe 1,5 s sperren, damit ein nachgeschobenes Tippen nicht gleich nochmal druckt */
    var kn = document.querySelectorAll("form button");
    kn.forEach(function (b) { b.dataset.warte = "1"; b.style.pointerEvents = "none"; });
    setTimeout(function () { kn.forEach(function (b) { delete b.dataset.warte; b.style.pointerEvents = ""; }); }, 1500);
    setTimeout(function () { t.classList.add("weg"); }, 4500);
    setTimeout(function () { t.remove(); }, 5200);
  }
})();
</script></body></html>"""

BESTAND = RAHMEN + """
{% if entwuerfe %}<h2>Nicht eingebucht</h2>
<div class="karte">
  <p class="leise">Hier meldete der Drucker einen Fehler. Kam kein Etikett: Nochmal drucken. Hast du es doch: Einbuchen. Brauchst du es nicht: Verwerfen.</p>
  {% for p in entwuerfe %}<div class="zeile" style="justify-content:space-between;align-items:center;gap:8px;margin:8px 0;flex-wrap:wrap">
    <span><b>{{ p.art }} – {{ p.teil }}</b><br><span class="leise">{{ code(p.id) }} · {{ de(p.datum) }}{% if p.gewicht_g %} · {{ p.gewicht_g }} g{% endif %}</span></span>
    <span style="display:flex;gap:6px">
      <form method="post" action="{{ url_for('tuete_drucken', nummer=p.id) }}"><input type="hidden" name="zurueck" value="liste"><button>Nochmal drucken</button></form>
      <form method="post" action="{{ url_for('tuete_einbuchen', nummer=p.id) }}"><input type="hidden" name="zurueck" value="liste"><button class="neben">Einbuchen</button></form>
      <form method="post" action="{{ url_for('tuete_verwerfen', nummer=p.id) }}"><button class="neben">Verwerfen</button></form>
    </span></div>{% endfor %}
</div>{% endif %}
<div class="karte zahlen">
  <div class="zahl"><b>{{ zeilen|length }}</b><span class="leise">Tüten in dieser Auswahl</span></div>
  <div class="zahl"><b>{{ kg }}</b><span class="leise">kg, davon {{ gewogen }} von {{ zeilen|length }} Tüten gewogen</span></div>
  <div class="zahl"><b>{{ aktiv.art if aktiv else '–' }}</b>
    <span class="leise">{{ 'aktive Wildart' if aktiv else 'keine Wildart aktiv' }}</span></div>
</div>
<a class="knopf" href="{{ url_for('etikett_von_hand') }}" style="margin:12px 0">Etikett von Hand</a>
{% if kacheln %}<div class="kategorien" role="navigation" aria-label="Kategorien">
  <a href="{{ url_for('bestand', status=f.status) }}" class="kat {{ 'an' if not gruppe }}" {{ 'aria-current=page' if not gruppe }}>
    <b>{{ kacheln|sum(attribute='anzahl') }}</b><span>Alle</span></a>
  {% for k in kacheln %}<a href="{{ url_for('bestand', gruppe=k.name, status=f.status) }}" class="kat {{ 'an' if gruppe == k.name }}" {{ 'aria-current=page' if gruppe == k.name }}>
    <b>{{ k.anzahl }}</b><span>{{ k.name }}</span>{% if k.gramm %}<small>{{ ('%.1f' % (k.gramm / 1000)).replace('.', ',') }} kg</small>{% endif %}</a>{% endfor %}
</div>
<p class="leise" style="margin:-2px 4px 10px;text-align:right"><a href="{{ url_for('kategorien_seite') }}">Kategorien bearbeiten</a></p>{% endif %}
{% if gruppe %}<h2>{{ gruppe }}{% if f.teil %} · {{ f.teil }}{% endif %}</h2>
{% if teilgruppen and not f.teil %}<div class="karte" style="padding:4px 14px"><ul class="menue">{% for t in teilgruppen %}
  <li><a href="{{ url_for('bestand', gruppe=gruppe, teil=t.teil, status=f.status) }}"><span style="flex:1">{{ t.teil }}<br>
    <span class="leise" style="font-weight:400">{% if t.arten|length > 1 or t.arten[0][0] != gruppe %}{% for a, n in t.arten %}{{ a }} {{ n }}{{ ' · ' if not loop.last }}{% endfor %} · {% endif %}{{ ('%.1f' % (t.gramm / 1000)).replace('.', ',') }} kg{% if t.ohne %} · {{ t.ohne }} ohne Gewicht{% endif %}</span></span>
    <b class="gross">{{ t.anzahl }}</b></a></li>{% endfor %}
</ul></div>{% elif f.teil %}<p class="leise" style="margin:-4px 4px 8px"><a href="{{ url_for('bestand', gruppe=gruppe, status=f.status) }}">Alle Teilstücke von {{ gruppe }}</a></p>{% endif %}{% endif %}
{% if haltbar_zahl %}<a class="karte haltbar-balken" href="{{ url_for('haltbarkeit') }}">
  <span class="kopfzeile"><b>Haltbarkeit</b><span class="leise">Übersicht ›</span></span>
  <span class="balken" role="img" aria-label="{{ haltbar_zahl.faellig }} fällig, {{ haltbar_zahl.bald }} in 14 Tagen, {{ haltbar_zahl.ok }} in Ordnung">
    {% if haltbar_zahl.faellig %}<span style="flex:{{ haltbar_zahl.faellig }};background:#f07a5a"></span>{% endif %}
    {% if haltbar_zahl.bald %}<span style="flex:{{ haltbar_zahl.bald }};background:#e8b04b"></span>{% endif %}
    {% if haltbar_zahl.ok %}<span style="flex:{{ haltbar_zahl.ok }};background:#5d7a45"></span>{% endif %}</span>
  <span class="legende"><span><i style="background:#f07a5a"></i><b>{{ haltbar_zahl.faellig }}</b> <span class="leise">fällig</span></span>
    <span><i style="background:#e8b04b"></i><b>{{ haltbar_zahl.bald }}</b> <span class="leise">in 14 Tagen</span></span>
    <span><i style="background:#5d7a45"></i><b>{{ haltbar_zahl.ok }}</b> <span class="leise">in Ordnung</span></span></span>
</a>{% endif %}
{% if rohware %}<h2>Rohware für die Wurst</h2>
<div class="karte" style="padding:4px 14px"><ul class="menue">{% for g in rohware %}
  <li><a href="{{ url_for('wiegen', art=g.art, teil=g.teil) if g.anzahl > g.gewogen else url_for('bestand', art=g.art, teil=g.teil) }}"><span style="flex:1">{{ g.art }} {{ g.teil }}<br>
    <span class="leise" style="font-weight:400">{{ g.anzahl }} Tüte{{ 'n' if g.anzahl != 1 }} · {{ ('%.1f' % (g.gramm / 1000)).replace('.', ',') }} kg gewogen
    {% if g.anzahl > g.gewogen %} · <span style="color:var(--hinweis)">{{ g.anzahl - g.gewogen }} ohne Gewicht</span>{% endif %}</span></span></a></li>{% endfor %}
</ul></div>
<p class="leise">Nicht verkäuflich. Antippen, um fehlende Gewichte nachzutragen.</p>{% endif %}
<h2>Auswahl</h2>
<form class="filter karte" method="get">
  {% if gruppe %}<input type="hidden" name="gruppe" value="{{ gruppe }}">{% endif %}
  <label>Status<select name="status">
    {% for w, n in [('lager','Im Lager'),('raus','Ausgelagert'),('storniert','Gelöscht'),('','Alle')] %}
    <option value="{{ w }}" {{ 'selected' if f.status == w }}>{{ n }}</option>{% endfor %}</select></label>
  <label>Wildart<select name="art"><option value="">Alle</option>
    {% for a in wahl.arten %}<option {{ 'selected' if f.art == a }}>{{ a }}</option>{% endfor %}</select></label>
  <label>Teilstück<select name="teil"><option value="">Alle</option>
    {% for a in wahl.teile %}<option {{ 'selected' if f.teil == a }}>{{ a }}</option>{% endfor %}</select></label>
  <label>Jahr<select name="jahr"><option value="0">Alle</option>
    {% for a in wahl.jahre %}<option {{ 'selected' if f.jahr|string == a }}>{{ a }}</option>{% endfor %}</select></label>
  <label>Gewicht<select name="ohne_gewicht">
    <option value="">egal</option><option value="1" {{ 'selected' if f.ohne_gewicht }}>nur ohne Gewicht</option></select></label>
  <label>Älter als<select name="monate">
    {% for m, n in [(0,'egal'),(3,'3 Monate'),(6,'6 Monate'),(12,'12 Monate')] %}
    <option value="{{ m }}" {{ 'selected' if f.monate == m }}>{{ n }}</option>{% endfor %}</select></label>
  <button>Anzeigen</button>
  <a href="{{ url_for('export', **request.args) }}">Als CSV für Excel</a>
</form>
{% if matrix and not gruppe %}<h2>Übersicht in Tüten</h2><div class="karte rollbar"><table>
  <tr><th>Teilstück</th>{% for a in spalten %}<th class="r">{{ a }}</th>{% endfor %}<th class="r">Summe</th></tr>
  {% for t, werte in matrix %}<tr><td>{{ t }}</td>{% for a in spalten %}
    <td class="r">{{ werte.get(a, '') }}</td>{% endfor %}<td class="r"><b>{{ werte.values()|sum }}</b></td></tr>{% endfor %}
</table></div>{% endif %}
<h2>Einzelne Tüten, älteste zuerst</h2><div class="karte rollbar">
{% if zeilen %}<table>
  <tr><th></th><th>Nummer</th><th>Wildart</th><th>Teilstück</th><th>Datum</th><th class="r">Gewicht</th><th>Status</th></tr>
  {% for p in zeilen %}<tr><td class="aktion">{% if p.status != 'storniert' %}<a class="eimer" title="Löschen" aria-label="{{ code(p.id) }} löschen"
      href="{{ url_for('tuete_loeschen', nummer=p.id, zurueck=hier) }}">{{ eimer|safe }}</a>{% endif %}</td>
    <td><a href="{{ url_for('tuete', nummer=p.id, zurueck=hier) }}">{{ code(p.id) }}</a></td>
    <td>{{ p.art }}</td><td>{% if p.stueckzahl %}{{ p.stueckzahl }}x {% endif %}{{ p.teil }}</td>
    <td>{{ de(p.datum) }}{% set h = haltbar_mark.get(p.id) %}{% if h %} <span class="marke {{ 'warn' if h[0] == 'abgelaufen' }}"
      title="verbrauchen bis {{ de(h[1]) }}">{{ 'fällig' if h[0] == 'abgelaufen' else 'bald fällig' }}</span>{% endif %}</td>
    <td class="r">{{ p.gewicht_g ~ ' g' if p.gewicht_g else '–' }}</td><td>{{ namen[p.status] }}</td></tr>{% endfor %}
</table>{% else %}<p class="leise">In dieser Auswahl gibt es keine Tüten.</p>{% endif %}</div>
<script>
/* Nach dem Bearbeiten einer Tüte wieder an derselben Stelle der Liste landen (nicht oben). */
(function () {
  var schluessel = "wk-liste:" + location.pathname + "?" + location.search.slice(1).split("&")
    .filter(function (x) { return x && x.indexOf("m=") !== 0; }).sort().join("&");
  function merken() {
    try { sessionStorage.setItem(schluessel, JSON.stringify({ y: window.scrollY, t: Date.now() })); } catch (e) {}
  }
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href*='/s/']");
    if (a) merken();
  }, true);
  var stand = null;
  try { stand = JSON.parse(sessionStorage.getItem(schluessel) || "null"); sessionStorage.removeItem(schluessel); } catch (e) {}
  if (!stand || Date.now() - stand.t > 30 * 60 * 1000) return;
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  function hin() { window.scrollTo(0, Math.min(stand.y, document.documentElement.scrollHeight - window.innerHeight)); }
  hin();
  requestAnimationFrame(hin);
  window.addEventListener("load", function () { hin(); setTimeout(hin, 120); });
})();
</script>
""" + ENDE

TUETE = RAHMEN + """
<a class="zurueck" href="{{ zurueck or url_for('bestand') }}">{{ pfeil|safe }} {{ 'Zurück zur Liste' if zurueck else 'Zurück zum Fleisch' }}</a>
{% if auto == 'aus' %}
<div class="karte modus-ok" role="status">
  <p class="modus-gross">✓ Ausgelagert</p>
  <p style="margin:4px 0 12px">{{ p.art }} – {% if p.stueckzahl %}{{ p.stueckzahl }}x {% endif %}{{ p.teil }}{% if p.gewicht_g %} · {{ p.gewicht_g }} g{% endif %}</p>
  <p class="leise" style="margin:0 0 12px">Nächste Tüte einfach mit der iPhone-Kamera scannen.</p>
  <form method="post" action="{{ url_for('tuete_ein', nummer=p.id) }}"><button class="neben gross">Rückgängig</button></form>
</div>
{% elif auto == 'schon' %}
<div class="karte modus-warn" role="status"><p class="modus-gross">War schon ausgelagert</p>
  <p class="leise" style="margin:4px 0 0">{{ code(p.id) }} · {{ p.art }} – {{ p.teil }}</p></div>
{% endif %}
{% if modus_min %}
<form class="modus-leiste" method="post" action="{{ url_for('auslagermodus') }}">
  <input type="hidden" name="zurueck" value="{{ url_for('tuete', nummer=p.id, m='Auslager-Modus aus.') }}">
  <span><b>Auslager-Modus an</b> · noch {{ modus_min }} Min.</span><button class="neben">Aus</button>
</form>
{% endif %}
<div class="karte">
  <p class="leise">{{ code(p.id) }} · {{ namen[p.status] }}</p>
  <p class="etikett">{{ p.art }} – {% if p.stueckzahl %}{{ p.stueckzahl }}x {% endif %}{{ p.teil }}</p>
  {% if rohware %}<p class="leise">Rohware für die Wurst – nicht verkäuflich.{% if not p.gewicht_g %} Bitte wiegen und Gewicht eintragen.{% endif %}</p>{% endif %}
  <p>{% if p.datum_art == 'monat' %}Eingepackt {{ p.datum[5:7] }}/{{ p.datum[:4] }}{% elif p.datum_art == 'keins' %}Etikett ohne Datum (angelegt {{ de(p.datum) }}){% else %}Eingepackt am {{ de(p.datum) }}{% endif %}{% if p.gewicht_g %} · {{ p.gewicht_g }} g{% endif %}</p>
  {% if haltbar_info and p.status in ('lager', 'entwurf') %}
  <details class="haltbar{{ ' warn' if haltbar_info.tage <= 0 }}">
    <summary><span>{% if haltbar_info.tage < 0 %}<b>Seit {{ -haltbar_info.tage }} {{ 'Tag' if haltbar_info.tage == -1 else 'Tagen' }} fällig</b>
      {% elif haltbar_info.tage == 0 %}<b>Heute fällig</b>{% else %}Verbrauchen bis{% endif %}
      {{ de(haltbar_info.bis) }}</span>
      <span class="leise">{{ {'tuete': 'eigenes Datum', 'teil': haltbar_info.monate ~ ' Monate (' ~ p.teil ~ ')', 'art': haltbar_info.monate ~ ' Monate (' ~ p.art ~ ')', 'allgemein': haltbar_info.monate ~ ' Monate'}[haltbar_info.herkunft] }} · ändern</span></summary>
    <form method="post" action="{{ url_for('tuete_haltbar', nummer=p.id) }}" style="margin-top:10px">
      <p class="leise" style="margin:0 0 6px">Monate ab Einpackdatum:</p>
      <div class="schnell" role="group" aria-label="Monate ab Einpackdatum">
        {% for m in (3, 6, 9, 12) %}<button class="neben" name="plus" value="{{ m }}" type="submit" aria-label="{{ m }} Monate">{{ m }}</button>{% endfor %}
      </div>
      <p class="leise" style="margin:10px 0 6px">oder ein festes Datum:</p>
      <div style="display:flex;gap:8px"><input name="bis" type="date" value="{{ p.verbrauchen_bis or haltbar_info.bis }}" style="flex:1">
        <button class="neben">Speichern</button></div>
      {% if p.verbrauchen_bis %}<button class="neben" name="standard" value="1" style="width:100%;margin-top:8px">Eigenes Datum entfernen</button>{% endif %}
    </form>
  </details>{% endif %}
  <p>{% if p.preis_cent is not none %}Preis auf dem Etikett: <b>{{ '%.2f'|format(p.preis_cent / 100)|replace('.', ',') }} €</b>{% else %}<span class="leise">Etikett ohne Preis</span>{% endif %}</p>
  {% if p.status == 'entwurf' %}
  <p><b>Nicht eingebucht.</b> Der Drucker hat beim Druck einen Fehler gemeldet. Wenn du dieses Etikett in der Hand hast,
  wurde es doch gedruckt.</p>
  <form method="post" action="{{ url_for('tuete_einbuchen', nummer=p.id) }}"><button class="gross">Jetzt einbuchen</button></form>
  <form method="post" action="{{ url_for('tuete_drucken', nummer=p.id) }}" style="margin-top:8px"><button class="neben gross">Nochmal drucken</button></form>
  {% elif p.status == 'lager' %}
  <form method="post" action="{{ url_for('tuete_aus', nummer=p.id) }}"><button class="gross">Auslagern</button></form>
  {% elif p.status in ('raus', 'storniert') %}
  <form method="post" action="{{ url_for('tuete_ein', nummer=p.id) }}"><button class="neben gross">Zurück ins Lager</button></form>
  {% endif %}
</div>
{% if p.status in ('lager', 'raus') and not modus_min and (weiter_scannen or p.status == 'lager') %}
<form class="karte" method="post" action="{{ url_for('auslagermodus') }}">
  <input type="hidden" name="an" value="1">
  <input type="hidden" name="zurueck" value="{{ url_for('tuete', nummer=p.id, m='Auslager-Modus an: Jetzt Tüten mit der iPhone-Kamera scannen, jede wird sofort ausgelagert.') }}">
  <p style="margin:0 0 10px"><b>Mehrere Tüten auslagern?</b><br><span class="leise">Im Auslager-Modus wird jede Tüte, die du mit der
  iPhone-Kamera scannst, beim Öffnen sofort ausgelagert. Aus nach 15 Minuten ohne Scan.</span></p>
  <button class="{{ 'gross' if weiter_scannen else 'neben gross' }}">Auslager-Modus an</button>
</form>
{% endif %}
{% if p.status == 'raus' and weiter_scannen %}{% set scanner_nur_live = true %}{% include "_scanner.html" %}{% endif %}
{% if p.status in ('lager', 'raus') %}
<h2 id="bezeichnung">Bezeichnung</h2>
<form class="karte" method="post" action="{{ url_for('tuete_umbenennen', nummer=p.id) }}" style="display:grid;gap:12px">
  <input type="hidden" name="zurueck" value="{{ zurueck or '' }}">
  <p class="leise" style="margin:0">Steht etwas anderes in der Tüte als auf dem Etikett, z. B. nur ein halber Rücken? Hier ändern.</p>
  <label>Wildart<input name="art" value="{{ p.art }}" list="arten-liste" maxlength="24" required autocomplete="off"></label>
  <label>Teilstück<input name="teil" value="{{ p.teil }}" list="teile-liste" maxlength="18" required autocomplete="off"
    placeholder="z. B. Rücken halb"></label>
  <label>Stück in der Tüte<input name="stueckzahl" type="number" inputmode="numeric" min="1" max="50"
    value="{{ p.stueckzahl or '' }}" placeholder="leer = ohne „2x“"></label>
  <datalist id="arten-liste">{% for a in arten %}<option value="{{ a }}">{% endfor %}</datalist>
  <datalist id="teile-liste">{% for t in teilliste %}<option value="{{ t }}">{% endfor %}</datalist>
  <button class="neben" style="justify-self:start">Speichern</button>
</form>
{% endif %}
{% if p.status != 'entwurf' %}
<h2>Gewicht</h2>
<form class="filter karte" method="post" action="{{ url_for('tuete_gewicht', nummer=p.id) }}">
  <input type="hidden" name="zurueck" value="{{ zurueck or '' }}">
  <label>Gramm<input name="gramm" type="number" inputmode="numeric" min="1" max="50000" value="{{ p.gewicht_g or '' }}"></label>
  <button class="neben">Speichern</button>
</form>
{% if p.status == 'lager' %}
<form method="post" action="{{ url_for('tuete_drucken', nummer=p.id) }}" style="margin-top:12px"><button class="neben gross">Etikett nochmal drucken</button></form>
{% endif %}
{% if p.status != 'storniert' %}
<h2>Löschen</h2>
<div class="karte"><a class="eimer" style="margin:0;padding:0;align-items:center;gap:8px;font-weight:600"
  href="{{ url_for('tuete_loeschen', nummer=p.id, zurueck=zurueck or None) }}">{{ eimer|safe }} Diese Tüte löschen</a></div>
{% endif %}
{% endif %}
""" + ENDE

HAND = RAHMEN + """
<a class="zurueck" href="{{ url_for('bestand') }}">{{ pfeil|safe }} Zurück zum Fleisch</a>
{% if nicht %}<div class="karte" style="border-color:var(--warn)">
  <p><b>{{ code(nicht.id) }} · {{ nicht.art }} – {{ nicht.teil }}</b> ist nicht eingebucht.{% if rest %} Danach noch {{ rest }} offen.{% endif %}</p>
  <div style="display:flex;gap:8px;flex-wrap:wrap">
    <form method="post" action="{{ url_for('tuete_drucken', nummer=nicht.id) }}" style="flex:1">
      <input type="hidden" name="zurueck" value="etikett"><input type="hidden" name="rest" value="{{ rest or '' }}">
      <button class="gross" style="width:100%">Erneut drucken</button></form>
    <form method="post" action="{{ url_for('tuete_einbuchen', nummer=nicht.id) }}"><input type="hidden" name="zurueck" value="etikett"><button class="neben">Kam doch</button></form>
    <form method="post" action="{{ url_for('tuete_verwerfen', nummer=nicht.id) }}"><input type="hidden" name="zurueck" value="etikett"><button class="neben">Verwerfen</button></form>
  </div></div>{% endif %}
{% if letzte %}<h2>Zuletzt</h2>
<div class="karte" style="padding:4px 14px">{% for e in letzte %}
  <a href="{{ url_for('etikett_von_hand', v=loop.index0) }}" class="zeile" style="display:flex;justify-content:space-between;gap:8px;padding:10px 0;{{ 'border-top:1px solid var(--linie);' if not loop.first }}text-decoration:none;color:inherit">
    <span><b>{{ e.art }} – {% if e.stueckzahl and e.stueckzahl|int > 1 %}{{ e.stueckzahl }}x {% endif %}{{ e.teil }}</b><br>
    <span class="leise">{{ {'heute': 'Datum heute', 'monat': (e.monat[5:7] ~ '/' ~ e.monat[:4]) if e.monat else 'Monat', 'tag': de(e.datum) if e.datum else 'Tag', 'keins': 'ohne Datum'}.get(e.datum_art, '') }}{% if e.gramm %} · {{ e.gramm }} g{% endif %}{% if e.preis %} · mit Preis{% endif %}</span></span>
    <span class="leise" style="align-self:center">›</span></a>{% endfor %}
</div>{% endif %}
<h2>Etikett</h2>
<form method="post" class="karte">
  <p class="feldname" style="margin-top:0">Wildart</p>
  <div class="wahl" role="radiogroup" aria-label="Wildart">{% for a in arten %}
    <label><input type="radio" name="art_wahl" value="{{ a }}" {{ 'checked' if w.art == a }}>{{ a }}</label>{% endfor %}</div>
  <label>Andere Wildart<input name="art" id="art_frei" maxlength="24" autocomplete="off" autocapitalize="words"
    value="{{ w.art if w.art not in arten }}" placeholder="z. B. Ente oder Reh Bock"></label>
  <p class="feldname">Teilstück</p>
  <div class="wahl" role="radiogroup" aria-label="Teilstück">{% for a in teilliste[:10] %}
    <label><input type="radio" name="teil_wahl" value="{{ a }}" {{ 'checked' if w.teil == a }}>{{ a }}</label>{% endfor %}</div>
  {% if teilliste|length > 10 %}<details {{ 'open' if w.teil in teilliste[10:] }} style="margin:-4px 0 8px">
    <summary class="leise" style="font-size:.9rem">Weitere Teilstücke ({{ teilliste|length - 10 }}) ▾</summary>
    <div class="wahl" role="radiogroup" aria-label="Weitere Teilstücke">{% for a in teilliste[10:] %}
    <label><input type="radio" name="teil_wahl" value="{{ a }}" {{ 'checked' if w.teil == a }}>{{ a }}</label>{% endfor %}</div>
  </details>{% endif %}
  <label>Anderes Teilstück<input name="teil" id="teil_frei" maxlength="18" autocomplete="off" autocapitalize="sentences"
    value="{{ w.teil if w.teil not in teilliste }}" placeholder="z. B. Schinken"></label>
  <label>Datum aufs Etikett<select name="datum_art" id="datum_art" onchange="datumZeigen()">
    {% for wert, text in [('heute','Heute'),('monat','Monat und Jahr'),('tag','Bestimmter Tag'),('keins','Ohne Datum')] %}
    <option value="{{ wert }}" {{ 'selected' if w.datum_art == wert }}>{{ text }}</option>{% endfor %}</select></label>
  <label id="feld_monat">Monat und Jahr<input name="monat" type="month" max="{{ heute[:7] }}" value="{{ w.monat }}"></label>
  <label id="feld_tag">Tag<input name="datum" type="date" max="{{ heute }}" value="{{ w.datum }}"></label>
  <script>function datumZeigen(){var a=document.getElementById('datum_art').value;
    document.getElementById('feld_monat').style.display=a=='monat'?'':'none';
    document.getElementById('feld_tag').style.display=a=='tag'?'':'none';}datumZeigen();</script>
  <div class="zeile" style="gap:10px">
    <label style="flex:1">Gramm (freiwillig)<input name="gramm" type="number" inputmode="numeric" min="1" max="50000" value="{{ w.gramm }}"></label>
    <label style="flex:1">Stück in der Tüte<input name="stueckzahl" type="number" inputmode="numeric" min="2" max="50" value="{{ w.stueckzahl }}" placeholder="z. B. 4"></label>
  </div>
  <div class="zeile" style="gap:10px">
    <label style="flex:1">Anzahl Etiketten<input name="anzahl" type="number" inputmode="numeric" min="1" max="20" value="{{ w.anzahl }}"></label>
  </div>
  <label class="haken" style="flex-direction:row;gap:10px;align-items:center"><input type="checkbox" name="preis" value="1" style="width:22px;height:22px;margin:0;flex:none" {{ 'checked' if w.preis }}>
    Preis aufs Etikett <span class="leise">(Kilopreis × Gewicht)</span></label>
  <p class="preiszeile leise" id="preiszeile" aria-live="polite"></p>
  <script>
  (function () {
    var kilo = {{ kilopreise|tojson }}, f = document.currentScript.closest("form");
    function wert(name) {
      var frei = f.elements[name].value.trim().replace(/\\s+/g, " ");
      if (frei) return frei;
      var r = f.querySelector("input[name=" + name + "_wahl]:checked");
      return r ? r.value : "";
    }
    function euro(c) { return (c / 100).toFixed(2).replace(".", ",") + " €"; }
    function zeigen() {
      var art = wert("art"), teil = wert("teil"), g = parseInt(f.elements.gramm.value, 10) || 0;
      var k = kilo[art.split(" ")[0] + "|" + teil]; if (k == null) k = kilo[art + "|" + teil];
      var an = f.elements.preis.checked, z = document.getElementById("preiszeile"), t = "";
      if (!art || !teil) t = "";
      else if (k == null) t = "Für " + art + " – " + teil + " ist kein Kilopreis hinterlegt." + (an ? " So wird nicht gedruckt." : "");
      else if (!g) t = euro(k) + "/kg. Gewicht eintragen, dann steht hier der Preis.";
      else t = euro(k) + "/kg × " + g + " g = " + euro(Math.round(k * g / 1000)) + (an ? " – kommt aufs Etikett." : " – nicht aufs Etikett (Haken fehlt).");
      z.textContent = t;
      z.style.color = an && (k == null || !g) && art && teil ? "var(--warn)" : "";
    }
    // Chip gewählt: Freitext leeren; Freitext getippt: Chip abwählen.
    ["art", "teil"].forEach(function (n) {
      f.querySelectorAll("input[name=" + n + "_wahl]").forEach(function (r) {
        r.addEventListener("change", function () { f.elements[n].value = ""; zeigen(); });
      });
      f.elements[n].addEventListener("input", function () {
        if (this.value.trim()) f.querySelectorAll("input[name=" + n + "_wahl]").forEach(function (r) { r.checked = false; });
        zeigen();
      });
    });
    ["gramm", "preis"].forEach(function (n) { f.elements[n].addEventListener("input", zeigen); f.elements[n].addEventListener("change", zeigen); });
    zeigen();
  })();
  </script>
  <p class="leise">Jedes Etikett bekommt eine eigene Nummer mit QR-Code und kommt nach dem Druck ins Lager.
  Die Wildart der Sprachsteuerung bleibt dabei unverändert.</p>
  <button class="gross">Drucken</button>
</form>
<p class="leise" style="text-align:center;margin-top:14px">Nur Text oder eine Zahl, ohne QR-Code?
  <a href="{{ url_for('textetikett') }}">Text-Etikett</a></p>
""" + ENDE

LOESCHEN = RAHMEN + """
<a class="zurueck" href="{{ zurueck or url_for('bestand') }}">{{ pfeil|safe }} Zurück zum Fleisch</a>
<div class="karte">
  <p class="etikett">{{ p.art }} – {{ p.teil }}</p>
  <p class="leise">{{ code(p.id) }} · {{ de(p.datum) }}{% if p.gewicht_g %} · {{ p.gewicht_g }} g{% endif %}</p>
  <p>Diese Tüte aus dem Bestand löschen? Du findest sie danach noch unter dem Status „Gelöscht“ und kannst sie zurückholen.</p>
  <div class="zeile">
    <a class="knopf" href="{{ zurueck or url_for('bestand') }}">Abbrechen</a>
    <form method="post"><input type="hidden" name="zurueck" value="{{ zurueck or '' }}"><button class="gefahr gross">Löschen</button></form>
  </div>
</div>
""" + ENDE

SCAN = RAHMEN + """
{% set scanner_knopf = 'Mit Kamera scannen' %}{% include "_scanner.html" %}
<div class="karte">
  <form method="post" class="filter"><label style="flex:1">Etikett scannen oder Nummer eintippen; die Tüte wird sofort ausgelagert.
    <input name="eingabe" autofocus autocomplete="off" placeholder="W-000123 oder P-000045"></label><button>Auslagern</button></form>
</div>
<h2>Etikett suchen</h2>
<form class="karte filter" method="get" action="{{ url_for('finden') }}"><label style="flex:1">Nummer vom Etikett – nur öffnen,
  z. B. zum Nachdrucken. Nichts wird ausgelagert.<input name="n" autocomplete="off" placeholder="W-000123 oder P-000045"></label>
  <button class="neben">Öffnen</button></form>
{% if letzte %}<h2>Zuletzt</h2><p><a href="{{ url_for('tuete', nummer=letzte.id) }}">{{ code(letzte.id) }}</a>
  {{ letzte.art }} – {{ letzte.teil }}</p>{% endif %}
""" + ENDE

NAMEN = {"lager": "Im Lager", "raus": "Ausgelagert", "storniert": "Gelöscht", "entwurf": "Entwurf"}


def de(datum):
    j, m, t = datum.split("-")
    return f"{t}.{m}.{j}"


def nummer_aus(text):
    """Liest eine Nummer aus Klartext, W-Code oder dem Link im QR-Code."""
    t = (text or "").strip()
    m = re.search(r"/s/(\d{1,9})/?$", t) or re.fullmatch(r"(?:[Ww]-?)?(\d{1,9})", t)
    return int(m.group(1)) if m else None


def _ganz(wert):
    try:
        return max(int(wert), 0)
    except (TypeError, ValueError):
        return 0


def _gewicht(wert):
    """Leer oder 0 heißt: kein Gewicht genannt. Alles andere muss plausibel sein."""
    if wert in (None, "", 0, "0"):
        return None
    try:
        gramm = int(wert)
    except (TypeError, ValueError):
        raise Fehler("gewicht_ungueltig")
    if not 0 < gramm <= 50000:
        raise Fehler("gewicht_ungueltig")
    return gramm


def _text(daten, feld):
    wert = str((daten or {}).get(feld, "")).strip()
    return wert if 0 < len(wert) <= 40 else None


def erstelle_app(pfad, uhr=None):
    app = Flask(__name__)
    d = Datenbank(pfad, uhr)
    def bereich_von(pfad):
        teil = (pfad or "/").strip("/").split("/")[0].split(".")[0]
        return BEREICH.get(teil, "")

    def offene_zahl():
        """Offene Bestellungen für den Zähler unten an „Bestellungen“."""
        vk = app.config.get("VERKAUF")
        try:
            return len(vk.bestellungen("offen")) if vk else 0
        except Exception:
            return 0

    kontext = dict(stil=STIL, code=code, de=de, namen=NAMEN, pfeil=PFEIL, eimer=EIMER,
                   bereich_von=bereich_von, symbole=SYMBOLE, offene_zahl=offene_zahl)

    @app.get("/mehr")
    def mehr():
        vorlage = RAHMEN + """
<div class="karte" style="padding:4px 14px"><ul class="menue">
  <li><a href="{{ url_for('packliste') }}">{{ symbole.packliste|safe }}Packliste</a></li>
  <li><a href="{{ url_for('kunden') }}">{{ symbole.kunden|safe }}Kunden</a></li>
  <li><a href="{{ url_for('scan') }}">{{ symbole.scannen|safe }}Scannen</a></li>
  <li><a href="{{ url_for('auswertung') }}">{{ symbole.auswertung|safe }}Auswertung</a></li>
  <li><a href="{{ url_for('erinnerung_seite') }}">{{ symbole.glocke|safe }}Zahlungen &amp; Erinnerung</a></li>
  <li><a href="{{ url_for('haltbarkeit') }}">{{ symbole.uhr|safe }}Haltbarkeit im Frost</a></li>
  <li><a href="{{ url_for('kategorien_seite') }}">{{ symbole.fleisch|safe }}Fleisch-Kategorien</a></li>
  <li><a href="{{ url_for('teilstuecke') }}">{{ symbole.fleisch|safe }}Teilstücke</a></li>
  <li><a href="{{ url_for('textetikett') }}">{{ symbole.text|safe }}Text-Etikett</a></li>
  <li><a href="{{ url_for('bilder_seite') }}">{{ symbole.bild|safe }}Bilder &amp; Aufkleber</a></li>
  <li><a href="{{ url_for('preise') }}">{{ symbole.preise|safe }}Kilopreise Fleisch</a></li>
  <li><a href="{{ url_for('sprache_ki') }}">{{ symbole.mikro|safe }}Sprachassistent mit KI</a></li>
  <li><a href="{{ url_for('sicherung') }}">{{ symbole.sicherung|safe }}Sicherung</a></li>
  <li><a href="{{ url_for('zugang_seite') }}">{{ symbole.sicherung|safe }}Zugang &amp; PIN</a></li>
</ul></div>
<p class="leise" style="text-align:center;margin-top:24px">Wildkammer {{ version }}</p>
""" + ENDE
        return render_template_string(vorlage, titel="Mehr", version=VERSION, **kontext)
    innen = app.wsgi_app

    def mit_ingress_pfad(umgebung, antwort):
        # In der Home-Assistant-App liegt die Seite unter einem eigenen Pfad.
        pfad_ha = umgebung.get("HTTP_X_INGRESS_PATH", "")
        if re.fullmatch(r"/api/hassio_ingress/[\w-]+", pfad_ha):
            umgebung["SCRIPT_NAME"] = pfad_ha
        return innen(umgebung, antwort)

    app.wsgi_app = mit_ingress_pfad

    app.config["ZUGANG"] = os.environ.get("WILDKAMMER_ZUGANG", "an") != "aus"
    app.config["SCHLUESSEL"] = zugang.schluessel_laden(
        os.path.join(os.path.dirname(os.path.abspath(str(pfad))), "wildkammer-schluessel"))
    # Nur wenn die Pakete mit Schlüssel in Home Assistant liegen, wird er verlangt (sonst gingen Sprachbefehle kaputt)
    app.config.setdefault("SCHLUESSEL_PFLICHT", True)
    sperre = zugang.Sperre()

    def _pin_und_stand():
        vk = app.config["VERKAUF"]
        pin = vk.einstellung("zugang_pin")
        if not pin:
            pin = zugang.pin_neu()
            vk.einstellung_setzen("zugang_pin", pin)
        return pin, vk.einstellung("zugang_stand") or "1"

    def _ingress():
        return request.remote_addr == zugang.INGRESS

    @app.before_request
    def zugang_pruefen():
        if not app.config["ZUGANG"] or _ingress():
            return
        kopf = request.headers.get(zugang.KOPF, "")
        if kopf and hmac.compare_digest(kopf, app.config["SCHLUESSEL"]):
            return
        if request.path.startswith("/api/") and not app.config["SCHLUESSEL_PFLICHT"]:
            return
        if request.endpoint == "anmelden":
            return
        _, stand = _pin_und_stand()
        geraet = request.cookies.get(zugang.COOKIE, "")
        if geraet and hmac.compare_digest(geraet, zugang.geraet_wert(app.config["SCHLUESSEL"], stand)):
            return
        if request.path.startswith("/api/"):
            return jsonify(ok=False, fehler="nicht_angemeldet"), 401
        return redirect(url_for("anmelden", weiter=request.full_path.rstrip("?")), 303)

    @app.route("/anmelden", methods=["GET", "POST"])
    def anmelden():
        weiter = request.values.get("weiter") or "/"
        if not weiter.startswith("/") or weiter.startswith("//"):
            weiter = "/"
        meldung = None
        if request.method == "POST":
            adresse = request.remote_addr or "?"
            pin, stand = _pin_und_stand()
            if sperre.gesperrt(adresse):
                meldung = "Zu viele falsche Versuche. Bitte in 15 Minuten nochmal."
            elif hmac.compare_digest((request.form.get("pin") or "").strip(), pin):
                sperre.richtig(adresse)
                antwort = redirect(weiter, 303)
                antwort.set_cookie(zugang.COOKIE, zugang.geraet_wert(app.config["SCHLUESSEL"], stand),
                                   max_age=zugang.GUELTIG, httponly=True, samesite="Lax")
                return antwort
            else:
                sperre.falsch(adresse)
                meldung = "Die PIN stimmt nicht."
        vorlage = RAHMEN + """
<div class="karte">
  <p style="margin-top:0"><b>Dieses Handy ist noch nicht freigeschaltet.</b><br>
  <span class="leise">Die PIN steht in der Home-Assistant-App unter Wildkammer → Mehr → Zugang & PIN.
  Danach merkt sich dieses Gerät den Zugang.</span></p>
  <form method="post">
    <input type="hidden" name="weiter" value="{{ weiter }}">
    <label>PIN<input name="pin" type="password" inputmode="numeric" autocomplete="one-time-code" autofocus required
      maxlength="8" pattern="[0-9]{4,8}"></label>
    <p><button class="gross">Freischalten</button></p>
  </form>
</div>""" + ENDE
        return render_template_string(vorlage, titel="Freischalten", weiter=weiter, meldung=meldung,
                                      fehler=bool(meldung), **kontext)

    @app.route("/zugang", methods=["GET", "POST"])
    def zugang_seite():
        # PIN nur in der Home-Assistant-App zeigen, nicht über Port 8099
        if app.config["ZUGANG"] and not _ingress():
            abort(403)
        vk = app.config["VERKAUF"]
        pin, stand = _pin_und_stand()
        meldung, fehler = request.args.get("m"), False
        if request.method == "POST":
            if request.form.get("abmelden"):
                vk.einstellung_setzen("zugang_stand", str(int(stand) + 1))
                return redirect(url_for("zugang_seite", m="Alle Handys abgemeldet. Beim nächsten Scan fragt es nach der PIN."), 303)
            neu = (request.form.get("pin") or "").strip()
            if not re.fullmatch(r"[0-9]{4,8}", neu):
                meldung, fehler = "Die PIN muss aus 4 bis 8 Ziffern bestehen.", True
            else:
                vk.einstellung_setzen("zugang_pin", neu)
                vk.einstellung_setzen("zugang_stand", str(int(stand) + 1))
                return redirect(url_for("zugang_seite", m="Neue PIN gespeichert. Alle Handys müssen sie einmal neu eingeben."), 303)
        vorlage = RAHMEN + """
<a class="zurueck" href="{{ url_for('mehr') }}">{{ pfeil|safe }} Zurück</a>
<div class="karte">
  <p style="margin-top:0">Wer ein Etikett mit der Handykamera scannt oder die Wildkammer direkt über
  <b>Port 8099</b> öffnet, braucht einmal diese PIN. Danach merkt sich das Handy den Zugang.
  In der Home-Assistant-App braucht es keine PIN.</p>
  <p style="font-size:2rem;letter-spacing:.3em;margin:8px 0"><b>{{ pin }}</b></p>
</div>
<h2>PIN ändern</h2>
<form class="karte form-zeile" method="post">
  <label>Neue PIN (4–8 Ziffern)<input name="pin" inputmode="numeric" pattern="[0-9]{4,8}" maxlength="8" required></label>
  <button class="neben">Speichern</button>
</form>
<h2>Gemerkte Handys</h2>
<form class="karte" method="post" data-frage="Alle Handys abmelden? Beim nächsten Scan fragt es wieder nach der PIN.">
  <p class="leise" style="margin-top:0">Handy verloren oder verkauft? Dann hier alle abmelden.</p>
  <button class="neben" name="abmelden" value="1">Alle Handys abmelden</button>
</form>
{% if not pflicht %}<p class="leise">Hinweis: Die Home-Assistant-Pakete mit dem Schlüssel sind noch nicht eingespielt.
Bis dahin sind die Aufrufe von Home Assistant noch ohne Schlüssel erlaubt.</p>{% endif %}""" + ENDE
        return render_template_string(vorlage, titel="Zugang & PIN", pin=pin, meldung=meldung, fehler=fehler,
                                      pflicht=app.config["SCHLUESSEL_PFLICHT"], **kontext)

    @app.before_request
    def herkunft_pruefen():
        # Fremde Webseiten dürfen im Heimnetz keine Tüten auslagern.
        # Über die App prüft Home Assistant die Anmeldung schon selbst.
        herkunft = request.headers.get("Origin")
        if request.script_root:
            return
        if request.method == "POST" and herkunft and urlparse(herkunft).netloc != request.host:
            abort(403)

    _einmal = {}          # Formular-Kennung → Zeitpunkt; doppelt abgeschickte Formulare werden nicht nochmal ausgeführt
    _einmal_sperre = threading.Lock()

    @app.before_request
    def doppelt_verhindern():
        kennung = request.form.get("_einmal", "") if request.method == "POST" and request.mimetype != "application/json" else ""
        if not kennung:
            return
        jetzt = time.monotonic()
        with _einmal_sperre:
            for k in [k for k, t in _einmal.items() if jetzt - t > 600]:
                del _einmal[k]
            schon = kennung in _einmal
            _einmal[kennung] = jetzt
        if schon:
            ziel = request.referrer or request.path
            teile_ = urlparse(ziel)
            frage = [(k, v) for k, v in parse_qsl(teile_.query) if k not in ("m", "f")]
            frage += [("m", "Doppelt getippt – das wurde nur einmal ausgeführt.")]
            return redirect(teile_._replace(query=urlencode(frage)).geturl(), 303)

    @app.errorhandler(Fehler)
    def fachfehler(f):
        return jsonify(ok=False, fehler=f.kennwort, **f.info), 200

    def filter_werte():
        a = request.args
        return dict(
            art=a.get("art", ""), teil=a.get("teil", ""), status=a.get("status", "lager"),
            monate=_ganz(a.get("monate")), jahr=_ganz(a.get("jahr")), ohne_gewicht=a.get("ohne_gewicht") == "1",
        )

    # ---------- Schnittstelle für Home Assistant ----------
    @app.post("/api/wildart")
    def api_wildart():
        art = _text(request.get_json(silent=True), "art")
        if not art:
            raise Fehler("eingabe_fehlt")
        return jsonify(ok=True, **d.setze_art(art))

    @app.post("/api/neues-stueck")
    def api_neues_stueck():
        return jsonify(ok=True, **d.neues_stueck())

    @app.post("/api/anlegen")
    def api_anlegen():
        daten = request.get_json(silent=True) or {}
        teil = _text(daten, "teil")
        if not teil:
            raise Fehler("eingabe_fehlt")
        stk = _ganz(daten.get("stueckzahl"))
        return jsonify(ok=True, **d.anlegen(teil, _gewicht(daten.get("gewicht_g")), stk if 1 < stk <= 50 else None))

    @app.post("/api/eingabe")
    def api_eingabe():
        """Übersetzt die gesprochene Menge und das Gewicht. Legt selbst nichts an."""
        daten = request.get_json(silent=True) or {}
        anzahl = zahlen.menge(daten.get("menge"))
        if anzahl is None:
            raise Fehler("menge_ungueltig")
        try:
            gramm = zahlen.gewicht(daten.get("gewicht"))
        except ValueError:
            raise Fehler("gewicht_ungueltig")
        stueckzahl = 0
        vk = app.config.get("VERKAUF")
        # „4 mal Rücken“ bei einem Teilstück mit Stückzahl: ein Etikett „4x Rücken“ statt vier Etiketten
        if daten.get("modus") == "menge" and anzahl > 1 and vk and vk.ist_zaehlbar(daten.get("teil")):
            anzahl, stueckzahl = 1, anzahl
        return jsonify(ok=True, anzahl=anzahl, gewicht_g=gramm or 0, stueckzahl=stueckzahl)

    @app.get("/api/status")
    def api_status():
        z = d.aktiv()
        return jsonify(ok=True, art=z["art"] if z else "", stueck=z["id"] if z else 0)

    @app.post("/api/gedruckt/<int:nummer>")
    def api_gedruckt(nummer):
        return jsonify(ok=True, **d.gedruckt(nummer))

    @app.get("/api/letztes")
    def api_letztes():
        return jsonify(ok=True, **d.letztes())

    @app.post("/api/storno")
    def api_storno():
        """Ohne Angaben: das zuletzt gedruckte Etikett. JSON {"nummer": "W-000123"} oder {"anzahl": 3}."""
        x = request.get_json(silent=True) or {}
        return jsonify(ok=True, **etikett_hand.stornieren(d, x.get("nummer"), x.get("anzahl")))

    @app.get("/api/bestand")
    def api_bestand():
        teil = request.args.get("teil", "")
        zeilen = d.liste(teil=teil, art=request.args.get("art", ""))
        je = defaultdict(int)
        for p in zeilen:
            je[p["art"]] += 1
        teile = ", ".join(f"{n} {'Tüte' if n == 1 else 'Tüten'} {a}" for a, n in sorted(je.items()))
        text = f"{teil or 'Bestand'}: {teile}" if teile else f"{teil or 'Bestand'}: nichts vorhanden"
        gewogen = [p["gewicht_g"] for p in zeilen if p["gewicht_g"]]
        if gewogen:
            kilo = f"{sum(gewogen) / 1000:.1f}".replace(".", ",")
            text += f". {len(gewogen)} davon gewogen, zusammen {kilo} Kilogramm"
        return jsonify(ok=True, anzahl=len(zeilen), je_art=je, text=text)

    # ---------- Eigene Bilder für den Etikettendrucker ----------
    bilder_ordner = os.path.join(os.path.dirname(os.path.abspath(str(pfad))), "bilder")
    app.config["BILDER"] = bilder_ordner
    try:
        bilder.vorlagen_einspielen(os.environ.get("WILDKAMMER_BILDER_VORLAGEN", "/bilder"), bilder_ordner)
    except OSError as fehler:
        print("Wildkammer: Bildvorlagen nicht übernommen:", fehler)

    def _bild_antwort(tun):
        try:
            return jsonify(ok=True, **tun())
        except bilder.BildFehler as f:
            return jsonify(ok=False, fehler=f.kennwort, bilder=bilder.liste(app.config["BILDER"]))

    @app.post("/api/bild")
    def api_bild_speichern():
        daten = request.get_json(silent=True) or {}
        return _bild_antwort(lambda: dict(name=bilder.speichern(app.config["BILDER"], daten.get("name"), daten.get("daten"))))

    @app.get("/api/bild/<name>")
    def api_bild_holen(name):
        return _bild_antwort(lambda: dict(name=bilder.name_pruefen(name), daten=bilder.laden(app.config["BILDER"], name)))

    @app.get("/api/bilder")
    def api_bilder():
        return jsonify(ok=True, bilder=bilder.liste(app.config["BILDER"]))

    @app.get("/bilder/<name>/vorschau")
    def bild_vorschau(name):
        try:
            daten, mime = bilder.roh(app.config["BILDER"], name)
        except bilder.BildFehler:
            abort(404)
        return Response(daten, mimetype=mime, headers={"Cache-Control": "no-cache"})

    @app.route("/bilder", methods=["GET", "POST"])
    def bilder_seite():
        ordner = app.config["BILDER"]
        meldung, fehler = request.args.get("m"), request.args.get("f") == "1"
        texte = {"name_ungueltig": "Name: nur Buchstaben, Ziffern, - und _ (höchstens 40 Zeichen).",
                 "kein_bild": "Das ist kein PNG- oder JPEG-Bild.", "zu_gross": "Das Bild ist größer als 512 KB.",
                 "bild_unbekannt": "Bild nicht gefunden."}
        zurueck = lambda m, f=False: redirect(url_for("bilder_seite", m=m, f="1" if f else None), 303)
        if request.method == "POST":
            f = request.form
            try:
                if f.get("loeschen"):
                    bilder.loeschen(ordner, f["loeschen"])
                    return zurueck(f"{f['loeschen']} gelöscht.")
                if "datei" in request.files:
                    datei = request.files["datei"]
                    roh_daten = datei.read(bilder.GROESSE_MAX + 1)
                    if not roh_daten:
                        return zurueck("Bitte ein Bild auswählen.", True)
                    if len(roh_daten) > bilder.GROESSE_MAX:
                        raise bilder.BildFehler("zu_gross")
                    name = f.get("name") or os.path.splitext(datei.filename or "")[0]
                    import base64
                    name = bilder.speichern(ordner, name, base64.b64encode(roh_daten).decode())
                    return zurueck(f"{name} gespeichert.")
                name = bilder.name_pruefen(f.get("bild"))
                bilder.roh(ordner, name)
                anzahl = min(max(_ganz(f.get("anzahl")) or 1, 1), 20)
                breite = min(max(_ganz(f.get("breite")) or 50, 10), 50)
                hoehe = min(max(_ganz(f.get("hoehe")) or 50, 10), 200)
                dichte = min(max(_ganz(f.get("dichte")) or 3, 1), 5)
                drucken = app.config.get("BILD_DRUCKEN", druck.bild_drucken)
                n = drucken(name, anzahl, breite, hoehe, dichte)
                if n >= anzahl:
                    return zurueck(f"{anzahl} × {name} gedruckt.")
                if n:
                    return zurueck(f"Nur {n} von {anzahl} gedruckt – Drucker prüfen.", True)
                return zurueck("Der Drucker hat nicht gedruckt. Ist er an und verbunden?", True)
            except bilder.BildFehler as e:
                return zurueck(texte.get(e.kennwort, e.kennwort), True)
        vorlage = RAHMEN + """
<a class="zurueck" href="{{ url_for('mehr') }}">{{ pfeil|safe }} Zurück</a>
{% for b in liste %}<form class="karte" method="post" style="margin-bottom:12px">
  <input type="hidden" name="bild" value="{{ b }}">
  <div style="display:flex;gap:14px;align-items:center">
    <img src="{{ url_for('bild_vorschau', name=b) }}" alt="{{ b }}"
      style="width:88px;height:88px;object-fit:contain;background:#fff;border-radius:10px;flex:none">
    <div style="flex:1;min-width:0"><b>{{ b }}</b>
      <div class="feld" style="margin-top:8px">Anzahl<input name="anzahl" type="number" min="1" max="20" value="1"
        inputmode="numeric" data-stepper aria-label="Anzahl {{ b }}"></div></div>
  </div>
  {% set fb, fh = formate[b] %}<details style="margin-top:10px"><summary class="leise">Format: {{ fb }} × {{ fh }} mm, Dichte 3</summary>
    <div class="form-zeile" style="margin-top:8px">
      <label>Breite mm<input name="breite" type="number" min="10" max="50" value="{{ fb }}" inputmode="numeric"></label>
      <label>Höhe mm<input name="hoehe" type="number" min="10" max="200" value="{{ fh }}" inputmode="numeric"></label>
      <label>Dichte 1–5<input name="dichte" type="number" min="1" max="5" value="3" inputmode="numeric"></label>
    </div></details>
  <div style="display:flex;gap:8px;margin-top:12px">
    <button class="gross" style="flex:1">Drucken</button>
    <button class="neben" name="loeschen" value="{{ b }}" formnovalidate data-frage="{{ b }} löschen?" aria-label="{{ b }} löschen">{{ eimer|safe }}</button>
  </div>
</form>{% else %}<p class="leise">Noch keine Bilder gespeichert.</p>{% endfor %}
<h2>Neues Bild</h2>
<form class="karte" method="post" enctype="multipart/form-data">
  <label>Bild (PNG oder JPEG, höchstens 512 KB)<input type="file" name="datei" accept="image/png,image/jpeg" required></label>
  <label>Name (optional)<input name="name" maxlength="40" autocomplete="off" placeholder="z. B. logo"></label>
  <p class="leise">Am besten schwarz-weiß, 8 Pixel je mm: 400 × 400 Pixel für 50 × 50 mm.</p>
  <button class="neben gross">Speichern</button>
</form>""" + verkauf_web.SKRIPT + ENDE
        vorlage = vorlage.replace("<style>{{ stil|safe }}", "<style>{{ stil|safe }}" + verkauf_web.STIL_EXTRA)
        namen = bilder.liste(ordner)
        return render_template_string(vorlage, titel="Bilder & Aufkleber", liste=namen,
                                      formate={n: bilder.format_mm(ordner, n) for n in namen},
                                      meldung=meldung, fehler=fehler, **kontext)

    # ---------- Oberfläche ----------
    @app.get("/fleisch")
    def bestand():
        f = filter_werte()
        zeilen = d.liste(**f)
        vk = app.config.get("VERKAUF")
        kat = kategorien.Kategorien(vk) if vk else None
        gruppe = (request.args.get("gruppe") or "").strip()
        kacheln, teilgruppen = [], []
        if kat:
            liste = kat.liste()
            kacheln = kat.uebersicht(d.liste(**dict(f, art="", teil="")))
            if gruppe:
                zeilen = [p for p in zeilen if kat.von(p["art"], liste) == gruppe]
                je_teil = {}
                for p in zeilen:
                    t = je_teil.setdefault(p["teil"], {"teil": p["teil"], "anzahl": 0, "gramm": 0, "ohne": 0, "arten": defaultdict(int)})
                    t["anzahl"] += 1
                    t["gramm"] += p["gewicht_g"] or 0
                    t["ohne"] += 0 if p["gewicht_g"] else 1
                    t["arten"][p["art"]] += 1
                teilgruppen = sorted(je_teil.values(), key=lambda t: (-t["anzahl"], t["teil"].casefold()))
                for t in teilgruppen:
                    # „Schwarzwild Bache“ in der Kategorie Schwarzwild nur als „Bache“ zeigen
                    kurz = defaultdict(int)
                    for a, n in t["arten"].items():
                        rest = a[len(gruppe):].strip() if a.casefold().startswith(gruppe.casefold() + " ") else a
                        kurz[rest] += n
                    t["arten"] = sorted(kurz.items(), key=lambda x: -x[1])
        gewogen = [p["gewicht_g"] for p in zeilen if p["gewicht_g"]]
        je = defaultdict(lambda: defaultdict(int))
        for p in zeilen:
            je[p["teil"]][p["art"]] += 1
        spalten = sorted({p["art"] for p in zeilen})
        kg = f"{sum(gewogen) / 1000:.1f}".replace(".", ",")
        return render_template_string(
            BESTAND, titel="Wildkammer", meldung=request.args.get("m"), f=f, zeilen=zeilen,
            hier=url_for("bestand", **{k: v for k, v in request.args.items() if k != "m"}), wahl=_filterwahl(), aktiv=d.aktiv(),
            kg=kg, gewogen=len(gewogen), spalten=spalten, entwuerfe=d.entwuerfe(),
            haltbar_mark=haltbar.Haltbarkeit(app.config["VERKAUF"]).markierung(zeilen, d.uhr().date()) if app.config.get("VERKAUF") else {},
            haltbar_zahl=_haltbar_zahlen(),
            rohware=app.config["VERKAUF"].rohware() if app.config.get("VERKAUF") else [],
            matrix=[(t, dict(w)) for t, w in sorted(je.items())], kacheln=kacheln, gruppe=gruppe, teilgruppen=teilgruppen, **kontext,
        )

    def _haltbar_zahlen():
        if not app.config.get("VERKAUF"):
            return None
        g = haltbar.Haltbarkeit(app.config["VERKAUF"]).uebersicht(d.uhr().date())
        zahl = {"faellig": len(g["faellig"]), "bald": len(g["bald"]), "ok": len(g["monate"]) + len(g["spaeter"])}
        return zahl if sum(zahl.values()) else None

    def _filterwahl():
        """Filterlisten: feste Wildarten (inkl. Gemischt) und alle Teilstücke, auch wenn es noch keine Tüte davon gibt."""
        wahl = d.auswahl()
        vk = app.config.get("VERKAUF")
        eigene = [x["name"] for x in vk.teilstuecke()] if vk else []
        wahl["arten"] = list(dict.fromkeys(["Schwarzwild", "Reh", "Rotwild", "Damwild", "Gemischt", "Zubereitet"] + wahl["arten"]))
        wahl["teile"] = sorted(dict.fromkeys(wahl["teile"] + teile.STANDARD + eigene), key=str.casefold)
        return wahl

    def _tuete_oder_404(nummer, entwurf_ok=False):
        p = d.paket(nummer)
        if not p or (p["status"] == "entwurf" and not entwurf_ok):
            abort(404)
        return p

    def _modus_rest():
        """Sekunden, die der Auslager-Modus auf diesem Gerät noch läuft (0 = aus)."""
        try:
            bis = int(request.cookies.get("wk_auslagern", "0"))
        except ValueError:
            return 0
        return max(0, bis - int(d.uhr().timestamp()))

    def _modus_setzen(antwort):
        bis = int(d.uhr().timestamp()) + AUSLAGER_MINUTEN * 60
        antwort.set_cookie("wk_auslagern", str(bis), max_age=AUSLAGER_MINUTEN * 60, httponly=True, samesite="Lax",
                           path=request.script_root or "/")

    @app.get("/s/<int:nummer>")
    def tuete(nummer):
        # Auch Entwürfe zeigen: Der Drucker meldet manchmal einen Fehler, obwohl das Etikett gedruckt wurde.
        p = _tuete_oder_404(nummer, entwurf_ok=True)
        rest = _modus_rest()
        auto = None
        # Auslager-Modus: frisch gescannte Tüte (Aufruf ohne Zusätze, wie vom QR-Code) gleich auslagern
        if rest and not request.args:
            if p["status"] == "lager" and d.auslagern(nummer):
                auto, rest = "aus", AUSLAGER_MINUTEN * 60
                p = d.paket(nummer)
            elif p["status"] == "raus":
                auto = "schon"
        antwort = make_response(render_template_string(
            TUETE, titel=code(nummer), p=p, meldung=request.args.get("m"), rohware=ist_rohware(p["art"], p["teil"]),
            zurueck=_sicher_zurueck(request.args.get("zurueck")), weiter_scannen=request.args.get("m") == "Ausgelagert.",
            auto=auto, modus_min=-(-rest // 60) if rest else 0, **_vorschlaege(),
            haltbar_info=haltbar.Haltbarkeit(app.config["VERKAUF"]).info(p, d.uhr().date()) if app.config.get("VERKAUF") else None,
            **kontext
        ))
        if auto == "aus":
            _modus_setzen(antwort)   # jede Tüte verlängert den Modus
        return antwort

    @app.post("/s/<int:nummer>/haltbar")
    def tuete_haltbar(nummer):
        p = d.paket(nummer) or abort(404)
        f = request.form
        if f.get("standard"):
            d.verbrauchen_bis_setzen(nummer, None)
            meldung = "Eigenes Datum entfernt – es gilt wieder die allgemeine Haltbarkeit."
        else:
            if f.get("plus", "").isdigit():
                bis = haltbar.plus_monate(p["datum"], int(f["plus"])).isoformat()
            else:
                bis = f.get("bis", "")
            try:
                datetime.strptime(bis, "%Y-%m-%d")
            except ValueError:
                return redirect(url_for("tuete", nummer=nummer, m="Bitte ein gültiges Datum wählen."), 303)
            d.verbrauchen_bis_setzen(nummer, bis)
            meldung = f"Verbrauchen bis {datetime.strptime(bis, '%Y-%m-%d'):%d.%m.%Y} gespeichert."
        return redirect(url_for("tuete", nummer=nummer, m=meldung), 303)

    @app.post("/auslagermodus")
    def auslagermodus():
        ziel = _sicher_zurueck(request.form.get("zurueck")) or url_for("scan")
        antwort = redirect(ziel, 303)
        if request.form.get("an") == "1":
            _modus_setzen(antwort)
        else:
            antwort.delete_cookie("wk_auslagern", path=request.script_root or "/")
        return antwort

    @app.post("/s/<int:nummer>/einbuchen")
    def tuete_einbuchen(nummer):
        p = _tuete_oder_404(nummer, entwurf_ok=True)
        if p["status"] == "entwurf":
            d.gedruckt(nummer)
        if request.form.get("zurueck") == "liste":
            return redirect(url_for("bestand", m=f"{code(nummer)} eingebucht."), 303)
        if request.form.get("zurueck") == "etikett":
            return redirect(url_for("etikett_von_hand", v=0, m=f"{code(nummer)} eingebucht."), 303)
        return redirect(url_for("tuete", nummer=nummer, m="Eingebucht."), 303)

    @app.post("/s/<int:nummer>/verwerfen")
    def tuete_verwerfen(nummer):
        d.entwurf_verwerfen(nummer)
        if request.form.get("zurueck") == "etikett":
            return redirect(url_for("etikett_von_hand", v=0, m=f"{code(nummer)} verworfen."), 303)
        return redirect(url_for("bestand", m=f"{code(nummer)} verworfen."), 303)

    @app.post("/s/<int:nummer>/aus")
    def tuete_aus(nummer):
        _tuete_oder_404(nummer)
        d.auslagern(nummer)
        return redirect(url_for("tuete", nummer=nummer, m="Ausgelagert."), 303)

    @app.post("/s/<int:nummer>/ein")
    def tuete_ein(nummer):
        _tuete_oder_404(nummer)
        d.einlagern(nummer)
        return redirect(url_for("tuete", nummer=nummer, m="Wieder im Lager."), 303)

    @app.route("/s/<int:nummer>/loeschen", methods=["GET", "POST"])
    def tuete_loeschen(nummer):
        p = _tuete_oder_404(nummer)
        if request.method == "POST":
            d.loeschen(nummer)
            ziel = _sicher_zurueck(request.form.get("zurueck"))
            if ziel:
                return redirect(f"{ziel}{'&' if '?' in ziel else '?'}m={code(nummer)}+gelöscht.", 303)
            return redirect(url_for("bestand", m=f"{code(nummer)} gelöscht."), 303)
        return render_template_string(LOESCHEN, titel="Löschen", p=p,
                                      zurueck=_sicher_zurueck(request.args.get("zurueck")), **kontext)

    @app.post("/s/<int:nummer>/gewicht")
    def tuete_gewicht(nummer):
        _tuete_oder_404(nummer)
        g = _ganz(request.form.get("gramm"))
        d.gewicht(nummer, g if 0 < g <= 50000 else None)
        ziel = _sicher_zurueck(request.form.get("zurueck"))
        if ziel:
            trenn = "&" if "?" in ziel else "?"
            return redirect(f"{ziel}{trenn}m={code(nummer)}+gespeichert", 303)
        return redirect(url_for("tuete", nummer=nummer, m="Gewicht gespeichert."), 303)

    def _vorschlaege():
        """Wildarten und Teilstücke für die Auswahl beim Umbenennen."""
        vk = app.config.get("VERKAUF")
        haeufig = d.haeufigkeit()
        eigene = [t["name"] for t in vk.teilstuecke()] if vk else []
        teilliste = list(dict.fromkeys(teile.STANDARD + eigene + list(haeufig["teile"])))
        arten = list(dict.fromkeys(["Schwarzwild", "Reh", "Rotwild", "Damwild", "Gemischt", "Zubereitet"]
                                   + list(haeufig["arten"])))
        return {"arten": arten, "teilliste": teilliste}

    @app.post("/s/<int:nummer>/umbenennen")
    def tuete_umbenennen(nummer):
        p = _tuete_oder_404(nummer)
        art = " ".join((request.form.get("art") or "").split())[:24]
        teil = " ".join((request.form.get("teil") or "").split())[:18]
        stk = _ganz(request.form.get("stueckzahl"))
        ziel = _sicher_zurueck(request.form.get("zurueck"))
        if not art or not teil or not 0 <= stk <= 50:
            return redirect(url_for("tuete", nummer=nummer, zurueck=ziel or None,
                                    m="Wildart und Teilstück angeben, Stück 1 bis 50."), 303)
        d.umbenennen(nummer, art, teil, stk or None)
        neu = f"{art} – " + (f"{stk}x " if stk > 1 else "") + teil
        hinweis = " Neues Etikett drucken, falls das alte nicht mehr stimmt." if p["status"] == "lager" else ""
        return redirect(url_for("tuete", nummer=nummer, zurueck=ziel or None, m=f"Geändert: {neu}.{hinweis}"), 303)

    def _sicher_zurueck(ziel):
        """Nur eigene Seiten als Rücksprung (kein Weiterleiten auf fremde Adressen)."""
        ziel = (ziel or "").strip()
        if not ziel.startswith("/") or ziel.startswith("//") or "\\" in ziel:
            return ""
        return ziel.split("&m=")[0].split("?m=")[0]

    @app.route("/wiegen", methods=["GET", "POST"])
    def wiegen():
        """Tüten ohne Gewicht nacheinander wiegen: Gramm eintippen, Speichern, nächste."""
        art, teil = request.values.get("art", ""), request.values.get("teil", "")
        meldung = request.args.get("m")
        if request.method == "POST":
            gespeichert = 0
            for k, wert in request.form.items():
                if k.startswith("g") and k[1:].isdigit() and wert.strip():
                    g = _ganz(wert)
                    if 0 < g <= 50000 and d.paket(int(k[1:])):
                        d.gewicht(int(k[1:]), g)
                        gespeichert += 1
            return redirect(url_for("wiegen", art=art or None, teil=teil or None,
                                    m=f"{gespeichert} Gewicht{'e' if gespeichert != 1 else ''} gespeichert."), 303)
        zeilen = d.liste(art=art, teil=teil, ohne_gewicht=True)
        if not art and not teil:
            zeilen = [p for p in zeilen if ist_rohware(p["art"], p["teil"])]
        hier = url_for("wiegen", art=art or None, teil=teil or None)
        vorlage = RAHMEN + """
<a class="zurueck" href="{{ url_for('bestand') }}">{{ pfeil|safe }} Zurück zum Fleisch</a>
{% if zeilen %}<form method="post" class="karte" style="padding:4px 14px">
  <input type="hidden" name="art" value="{{ art }}"><input type="hidden" name="teil" value="{{ teil }}">
  {% for p in zeilen %}<div style="display:flex;gap:10px;align-items:center;padding:10px 0;{{ 'border-top:1px solid var(--linie)' if not loop.first }}">
    <span style="flex:1;min-width:0"><a href="{{ url_for('tuete', nummer=p.id, zurueck=hier) }}"><b>{{ code(p.id) }}</b></a><br>
      <span class="leise">{{ p.art }} {{ p.teil }} · {{ de(p.datum) }}</span></span>
    <label style="width:110px;margin:0"><span class="leise">Gramm</span><input name="g{{ p.id }}" type="number" inputmode="numeric"
      min="1" max="50000" aria-label="Gramm {{ code(p.id) }}"></label>
  </div>{% endfor %}
  <p><button class="gross">Gewichte speichern</button></p>
  <p class="leise">Leere Felder bleiben offen. Gespeicherte Tüten verschwinden aus dieser Liste.</p>
</form>{% else %}<div class="karte"><p class="ok" style="margin:0"><b>✓ Alle Tüten{{ ' ' ~ art ~ ' ' ~ teil if art or teil }} sind gewogen.</b></p></div>{% endif %}
""" + ENDE
        titel = f"Wiegen: {art} {teil}".strip() if (art or teil) else "Rohware wiegen"
        return render_template_string(vorlage, titel=titel, zeilen=zeilen, art=art, teil=teil, hier=hier,
                                      meldung=meldung, **kontext)

    def _letzte_eingaben(vk):
        if not vk:
            return []
        try:
            return json.loads(vk.einstellung("etikett_letzte") or "[]")
        except ValueError:
            return []

    def _eingabe_merken(vk, w):
        """Die letzten 8 Eingaben fürs Etikett von Hand; gleiche Eingaben (bis aufs Gewicht) nur einmal."""
        if not vk:
            return
        felder = ("art", "teil", "datum_art", "monat", "datum", "stueckzahl", "preis")
        neu = {k: w.get(k, "") for k in felder + ("gramm",)}
        schluessel = lambda e: tuple(str(e.get(k, "")).lower() for k in felder if k != "datum" or e.get("datum_art") == "tag")
        liste = [neu] + [e for e in _letzte_eingaben(vk) if schluessel(e) != schluessel(neu)]
        vk.einstellung_setzen("etikett_letzte", json.dumps(liste[:8], ensure_ascii=False))

    def _drucken(etikett):
        return app.config.get("DRUCKEN", druck.drucken)(etikett)

    @app.post("/s/<int:nummer>/drucken")
    def tuete_drucken(nummer):
        p = _tuete_oder_404(nummer, entwurf_ok=True)
        zurueck = request.form.get("zurueck")
        rest = _ganz(request.form.get("rest"))
        ok = _drucken(d.etikett(nummer))
        if ok and p["status"] == "entwurf":
            d.gedruckt(nummer)
        if zurueck == "etikett":
            if not ok:
                return redirect(url_for("etikett_von_hand", nicht=nummer, rest=rest or None, v=0,
                                        m="Wieder nicht gedruckt. Drucker an und in der Nähe?"), 303)
            m = "Gedruckt und eingebucht." + (f" Noch {rest} offen – tippe unten auf Drucken." if rest else "")
            return redirect(url_for("etikett_von_hand", v=0, rest=rest or None, m=m), 303)
        if zurueck == "liste":
            return redirect(url_for("bestand", m="Gedruckt und eingebucht." if ok else "Der Drucker hat wieder einen Fehler gemeldet."), 303)
        if not ok:
            return redirect(url_for("tuete", nummer=nummer, m="Der Drucker hat einen Fehler gemeldet."), 303)
        return redirect(url_for("tuete", nummer=nummer, m="Gedruckt und eingebucht." if p["status"] == "entwurf" else "Gedruckt."), 303)

    @app.route("/etikett", methods=["GET", "POST"])
    def etikett_von_hand():
        heute = d.uhr().date().isoformat()
        aktiv = d.aktiv()
        w = dict(art=aktiv["art"] if aktiv else "", teil="", datum_art="heute", monat=heute[:7], datum=heute,
                 gramm="", stueckzahl="", anzahl="1", preis="")
        fehler = None
        vk = app.config.get("VERKAUF")
        letzte = _letzte_eingaben(vk)
        if request.method == "GET":
            v = request.args.get("v")
            if v is not None and v.isdigit() and int(v) < len(letzte):
                w.update({k: letzte[int(v)].get(k, w[k]) for k in w})
                w["anzahl"] = "1"
                if w["datum_art"] == "heute":
                    w["datum"] = heute
            if _ganz(request.args.get("rest")):
                w["anzahl"] = str(_ganz(request.args.get("rest")))
        if request.method == "POST":
            w = {k: (request.form.get(k) or "").strip() for k in w}
            # Freitext geht vor, sonst der angetippte Chip
            w["art"] = w["art"] or (request.form.get("art_wahl") or "").strip()
            w["teil"] = w["teil"] or (request.form.get("teil_wahl") or "").strip()
            art = " ".join(w["art"].split())
            teil = " ".join(w["teil"].split())
            gramm = _ganz(w["gramm"])
            anzahl = _ganz(w["anzahl"]) or 1
            stk = _ganz(w["stueckzahl"])
            w["datum_art"] = w["datum_art"] or ("tag" if w["datum"] else "heute")
            texte = {
                "wildart_fehlt": "Bitte eine Wildart eintragen (höchstens 24 Zeichen).",
                "teil_fehlt": "Bitte ein Teilstück eintragen (höchstens 18 Zeichen).",
                "monat_ungueltig": "Bitte Monat und Jahr wählen, nicht in der Zukunft.",
                "tag_ungueltig": "Bitte einen Tag wählen, nicht in der Zukunft.",
                "datum_ungueltig": "Bitte wählen, welches Datum aufs Etikett soll.",
                "gewicht_fehlt": "Für den Preis brauche ich das Gewicht.",
                "kein_kilopreis": f"Für {art} – {teil} ist kein Kilopreis hinterlegt (Mehr → Kilopreise Fleisch).",
                "gewicht_ungueltig": "Das Gewicht muss zwischen 1 und 50000 Gramm liegen.",
                "stueckzahl_ungueltig": "Stück in der Tüte: 1 bis 50.",
                "anzahl_ungueltig": "Bitte 1 bis 20 Etiketten.",
            }
            try:
                if w["gramm"] and not gramm:
                    raise Fehler("gewicht_ungueltig")
                if w["stueckzahl"] and not stk:
                    raise Fehler("stueckzahl_ungueltig")
                etikett_hand.pruefen(vk, art, teil, gramm, bool(w["preis"]), anzahl, stk, w["datum_art"], w["monat"],
                                     w["datum"], heute)
            except Fehler as f:
                fehler = texte.get(f.kennwort, f.kennwort)
            else:
                _eingabe_merken(vk, dict(w, art=art, teil=teil))
                erg = etikett_hand.drucken(d, vk, _drucken, art, teil, gramm, bool(w["preis"]), anzahl, stk,
                                           w["datum_art"], w["monat"], w["datum"], heute)
                fertig = erg["gedruckt"]
                if not erg["entwurf"]:
                    m = (f"{fertig} {'Etikett' if fertig == 1 else 'Etiketten'} {art} – {teil} gedruckt und eingebucht, "
                         + (f"mit Preis {etikett_hand.euro(erg['preis_cent'])}." if erg["preis_cent"] is not None
                            else "ohne Preis."))
                    return redirect(url_for("etikett_von_hand", v=0, m=m), 303)
                m = ("Der Drucker hat nicht gedruckt." if not fertig else
                     f"{fertig} von {anzahl} gedruckt, beim nächsten kam ein Fehler.")
                return redirect(url_for("etikett_von_hand", nicht=erg["entwurf"], rest=erg["rest"] or None,
                                        v=0, m=m), 303)
        nicht = None
        if request.method == "GET" and _ganz(request.args.get("nicht")):
            nicht = d.paket(_ganz(request.args.get("nicht")))
            if nicht and nicht["status"] != "entwurf":
                nicht = None
        haeufig = d.haeufigkeit()
        eigene = [t["name"] for t in vk.teilstuecke()] if vk else []
        # Häufig genutzte Teilstücke zuerst, danach die übrigen in gewohnter Reihenfolge
        alle_teile = list(dict.fromkeys(teile.STANDARD + eigene + list(haeufig["teile"])))
        teilliste = sorted(alle_teile, key=lambda t: (-haeufig["teile"].get(t, 0), alle_teile.index(t)))
        arten = list(dict.fromkeys(["Schwarzwild", "Reh", "Rotwild", "Damwild", "Gemischt", "Zubereitet"]
                                   + [a for a, _ in sorted(haeufig["arten"].items(), key=lambda x: -x[1])]))
        kilopreise = {f"{p['art']}|{p['teil']}": p["preis_kg_cent"] for p in vk.fleischpreise()} if vk else {}
        return render_template_string(HAND, titel="Etikett von Hand", w=w, fehler=bool(fehler or nicht),
                                      meldung=fehler or request.args.get("m"), heute=heute, letzte=letzte, nicht=nicht,
                                      rest=_ganz(request.args.get("rest")), arten=arten, teilliste=teilliste,
                                      kilopreise=kilopreise, **kontext)

    @app.get("/finden")
    def finden():
        roh = (request.args.get("n") or "").strip().upper()
        m = re.fullmatch(r"([WP])?-?\s*0*(\d{1,9})", roh)
        if not m:
            return redirect(url_for("scan", m="Nummer nicht erkannt, z. B. W-000123 oder P-000045."), 303)
        if m.group(1) == "P":
            return redirect(url_for("wurstpaket", nummer=int(m.group(2))), 303)
        return redirect(url_for("tuete", nummer=int(m.group(2))), 303)

    @app.route("/scan", methods=["GET", "POST"])
    def scan():
        meldung, fehler, letzte = request.args.get("m"), bool(request.args.get("m")), None
        if request.method == "POST":
            # Wurstpackungen (QR mit /w/ oder P-Nummer) öffnen ihre Seite; dort wird der Grund gewählt.
            w = re.search(r"/w/(\d{1,9})/?$", (request.form.get("eingabe") or "").strip()) \
                or re.fullmatch(r"[Pp]-?(\d{1,9})", (request.form.get("eingabe") or "").strip())
            if w:
                return redirect(url_for("wurstpaket", nummer=int(w.group(1))), 303)
            n = nummer_aus(request.form.get("eingabe"))
            p = d.paket(n) if n else None
            if p and p["status"] == "entwurf":
                return redirect(url_for("tuete", nummer=n), 303)
            if not p:
                meldung, fehler = "Diese Nummer gibt es nicht.", True
            elif d.auslagern(n):
                meldung, letzte = f"{code(n)} ausgelagert.", d.paket(n)
            else:
                meldung, fehler, letzte = f"{code(n)} war nicht im Lager.", True, p
        return render_template_string(
            SCAN, titel="Scannen", meldung=meldung, fehler=fehler, letzte=letzte, **kontext
        )

    @app.post("/scan/aus")
    def scan_aus():
        """Für den Kamera-Scanner: Etikett lesen und sofort auslagern, Antwort als JSON."""
        roh = (request.form.get("eingabe") or "").strip()
        w = re.search(r"/w/(\d{1,9})/?$", roh) or re.fullmatch(r"[Pp]-?(\d{1,9})", roh)
        if w:
            n = int(w.group(1))
            return jsonify(ok=True, ausgelagert=False, titel=f"Wurst P-{n:06d}",
                           meldung="Wurstpackung: Grund auf ihrer Seite wählen.",
                           link=url_for("wurstpaket", nummer=n), link_text="Öffnen")
        n = nummer_aus(roh)
        p = d.paket(n) if n else None
        if not p:
            return jsonify(ok=False, ausgelagert=False, titel="Unbekanntes Etikett",
                           meldung="Kein Wildkammer-Etikett erkannt." if not n else f"{code(n)} gibt es nicht.")
        titel = f"{code(n)} · {p['art']} – {p['teil']}" + (f" · {p['gewicht_g']} g" if p["gewicht_g"] else "")
        if p["status"] == "entwurf":
            return jsonify(ok=False, ausgelagert=False, nummer=n, titel=titel, meldung="Nicht eingebucht.",
                           link=url_for("tuete", nummer=n), link_text="Öffnen")
        if d.auslagern(n):
            return jsonify(ok=True, ausgelagert=True, nummer=n, titel=titel, meldung="Ausgelagert.")
        return jsonify(ok=False, ausgelagert=False, nummer=n, titel=titel,
                       meldung="War schon ausgelagert." if p["status"] == "raus" else "War nicht im Lager.")

    @app.post("/scan/ein/<int:nummer>")
    def scan_ein(nummer):
        p = d.paket(nummer)
        if not p:
            abort(404)
        d.einlagern(nummer)
        return jsonify(ok=True, nummer=nummer, meldung="Wieder im Lager.")

    @app.get("/export.csv")
    def export():
        f = filter_werte()
        puffer = io.StringIO()
        s = csv.writer(puffer, delimiter=";")
        s.writerow(["Nummer", "Wildart", "Teilstück", "Datum", "Gewicht (g)", "Status", "Ausgelagert"])
        for p in d.liste(**f):
            s.writerow([
                code(p["id"]), p["art"], p["teil"], de(p["datum"]), p["gewicht_g"] or "",
                NAMEN[p["status"]], (p["ausgelagert"] or "")[:16].replace("T", " "),
            ])
        # Das BOM lässt Excel die Umlaute richtig lesen.
        return Response(
            "﻿" + puffer.getvalue(), mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=wildkammer.csv"},
        )

    # ---------- Text-Etikett: freier Text, optional Datum, ohne QR-Code ----------
    TEXT_FEHLER = {"text_fehlt": "Bitte einen Text eingeben.",
                   "passt_nicht": "Passt nicht aufs Etikett – kürzer fassen oder 50 × 50 mm nehmen.",
                   "tag_ungueltig": "Bitte einen gültigen Tag wählen.", "format_ungueltig": "Unbekannte Etikettgröße.",
                   "anzahl_ungueltig": f"Anzahl 1 bis {textetikett.ANZAHL_MAX}.",
                   "zu_viele_vorlagen": f"Höchstens {textetikett.VORLAGEN_MAX} Vorlagen – erst eine löschen."}

    def _text_werte(x):
        art = str(x.get("datum_art") or "keins")
        fmt = str(x.get("format") or "50x30")
        return dict(text=str(x.get("text") or "")[:textetikett.TEXT_MAX * 2], datum_art=art if art in ("keins", "heute", "tag") else "keins",
                    tag=str(x.get("tag") or ""), format=fmt, anzahl=_ganz(x.get("anzahl")) or 1,
                    hochzaehlen=str(x.get("hochzaehlen") or "").lower() in ("1", "ja", "on", "true"),
                    schrift="maximal" if str(x.get("schrift") or "") == "maximal" else "normal",
                    ausrichtung="links" if str(x.get("ausrichtung") or "") == "links" else "mitte")

    _text_letzte, _text_merken = textetikett.letzte, textetikett.merken

    @app.post("/text/vorschau")
    def textetikett_vorschau():
        w = _text_werte(request.get_json(silent=True) or {})
        heute = d.uhr().date().isoformat()
        try:
            dt = textetikett.datum_text(w["datum_art"], w["tag"] or heute, heute)
            texte = textetikett.folge(textetikett.pruefen(w["text"], w["format"], bool(dt)), max(1, min(w["anzahl"], textetikett.ANZAHL_MAX)), w["hochzaehlen"])
            g = min(textetikett.beste_groesse(textetikett.pruefen(t, w["format"], bool(dt)), w["format"], bool(dt),
                                              w["schrift"] == "maximal") for t in texte)
            lay = textetikett.layout(texte[0], dt, w["format"], g, ausrichtung=w["ausrichtung"])
        except Fehler as f:
            return jsonify(ok=False, fehler=f.kennwort, text=TEXT_FEHLER.get(f.kennwort, f.kennwort))
        n = len(lay["zeilen"])
        hinweis = f"Schrift {textetikett.pt(g)} pt · {n} Zeile{'n' if n != 1 else ''}"
        if w["schrift"] == "normal" and g < textetikett.NORMAL:
            hinweis += f" · kleiner als {textetikett.NORMAL_PT} pt, damit es passt"
        if len(set(texte)) > 1:
            hinweis = f"{texte[0]} bis {texte[-1]} · " + hinweis
        return jsonify(ok=True, layout=lay, hinweis=hinweis)

    @app.route("/text", methods=["GET", "POST"], endpoint="textetikett")
    def textetikett_seite():
        vk = app.config["VERKAUF"]
        heute = d.uhr().date().isoformat()
        letzte = _text_letzte(vk)
        w = dict(text="", datum_art="keins", tag=heute, format="50x30", anzahl=1, hochzaehlen=False, schrift="normal",
                 ausrichtung="mitte")
        meldung, fehler = request.args.get("m"), bool(request.args.get("f"))
        vorlagen = textetikett.gespeichert(vk)
        v, g, geladen = request.args.get("v"), request.args.get("g"), None
        quelle = (letzte[int(v)] if v is not None and v.isdigit() and int(v) < len(letzte) else None)
        if g is not None:
            geladen = next((e for e in vorlagen if e.get("name") == g), None)
            quelle = geladen or quelle
        if quelle:
            w.update({k: quelle.get(k) or w[k] for k in textetikett._FELDER})
            if w["datum_art"] != "tag":
                w["tag"] = heute
        if request.method == "POST":
            w = _text_werte(request.form)
            drucker = app.config.get("TEXT_DRUCKEN", druck.text_drucken)
            try:
                erg = textetikett.drucken(drucker, w["text"], w["datum_art"], w["tag"] or heute, heute, w["format"],
                                          w["anzahl"], w["hochzaehlen"], w["schrift"] == "maximal", w["ausrichtung"])
                if erg["gedruckt"]:
                    _text_merken(vk, w)
                if erg["gedruckt"] == erg["anzahl"]:
                    return redirect(url_for("textetikett", m=textetikett.antwort(erg), v=0), 303)
                meldung, fehler = textetikett.antwort(erg), True
            except Fehler as f:
                meldung, fehler = TEXT_FEHLER.get(f.kennwort, f.kennwort), True
            letzte = _text_letzte(vk)
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "textetikett.html"),
                  encoding="utf-8") as f:
            vorlage = RAHMEN + f.read() + verkauf_web.SKRIPT + ENDE
        vorlage = vorlage.replace("<style>{{ stil|safe }}", "<style>{{ stil|safe }}" + verkauf_web.STIL_EXTRA)
        gespeicherte_namen = {e.get("text") for e in vorlagen}
        return render_template_string(vorlage, titel="Text-Etikett", w=w, letzte=letzte, meldung=meldung, fehler=fehler,
                                      vorlagen=vorlagen, geladen=geladen, gespeicherte_texte=gespeicherte_namen,
                                      text_max=textetikett.TEXT_MAX, anzahl_max=textetikett.ANZAHL_MAX, **kontext)

    @app.post("/text/speichern")
    def textetikett_speichern():
        vk = app.config["VERKAUF"]
        f = request.form
        if f.get("v", "").isdigit() and int(f["v"]) < len(_text_letzte(vk)):
            w = _text_letzte(vk)[int(f["v"])]
        else:
            w = _text_werte(f)
        try:
            name = textetikett.speichern(vk, w, f.get("name", ""))
            alt = f.get("alter_name", "")
            if alt and alt.casefold() != name.casefold():
                textetikett.vorlage_loeschen(vk, alt)    # umbenannt
        except Fehler as fe:
            return redirect(url_for("textetikett", m=TEXT_FEHLER.get(fe.kennwort, "Nicht gespeichert."), f=1), 303)
        return redirect(url_for("textetikett", m=f"Gespeichert als „{name}“.", g=name), 303)

    @app.post("/text/vorlage/drucken")
    def textetikett_vorlage_drucken():
        vk = app.config["VERKAUF"]
        heute = d.uhr().date().isoformat()
        e = next((x for x in textetikett.gespeichert(vk) if x.get("name") == request.form.get("name")), None)
        if not e:
            return redirect(url_for("textetikett", m="Vorlage nicht gefunden.", f=1), 303)
        anzahl = max(1, min(_ganz(request.form.get("anzahl")) or 1, textetikett.ANZAHL_MAX))
        try:
            erg = textetikett.drucken(app.config.get("TEXT_DRUCKEN", druck.text_drucken), e["text"], e.get("datum_art") or "keins",
                                      e.get("tag") or heute, heute, e.get("format") or "50x30", anzahl, False,
                                      e.get("schrift") == "maximal", e.get("ausrichtung") or "mitte")
        except Fehler as fe:
            return redirect(url_for("textetikett", m=TEXT_FEHLER.get(fe.kennwort, fe.kennwort), f=1), 303)
        if erg["gedruckt"]:
            _text_merken(vk, e)
        return redirect(url_for("textetikett", m=textetikett.antwort(erg), f=None if erg["gedruckt"] == anzahl else 1), 303)

    @app.post("/text/vorlage/loeschen")
    def textetikett_vorlage_loeschen():
        name = request.form.get("name", "")
        textetikett.vorlage_loeschen(app.config["VERKAUF"], name)
        return redirect(url_for("textetikett", m=f"Vorlage „{name}“ gelöscht."), 303)

    # ---------- Fleisch-Kategorien bearbeiten ----------
    KATEGORIEN_SEITE = """
<a class="zurueck" href="{{ url_for('bestand') }}">{{ pfeil|safe }} Zum Fleisch</a>
<p class="leise" style="margin:0 4px 12px">Jede Kategorie ist eine Kachel im Fleisch-Tab. Unter „Gehört dazu“ stehen die Wildarten,
  die darin landen – getrennt durch Komma. „Schwarzwild Bache“ passt zu „Bache“ und zu „Schwarzwild“.</p>
<form method="post" data-einmal="aus">
{% for k in liste %}<div class="karte katbearb">
  <div style="display:flex;gap:8px;align-items:flex-end">
    <label style="flex:1">Name<input name="name_{{ loop.index0 }}" value="{{ k.name }}" maxlength="24" autocomplete="off"></label>
    <button class="neben" name="tun" value="hoch:{{ loop.index0 }}" aria-label="{{ k.name }} nach oben" {{ 'disabled' if loop.first }}>↑</button>
    <button class="neben" name="tun" value="runter:{{ loop.index0 }}" aria-label="{{ k.name }} nach unten" {{ 'disabled' if loop.last }}>↓</button>
  </div>
  <label>Gehört dazu<input name="dazu_{{ loop.index0 }}" value="{{ k.dazu|join(', ') }}" autocomplete="off" placeholder="z. B. Frischling, Bache, Keiler"></label>
  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:8px">
    <span class="leise">{{ zahlen.get(k.name, 0) }} {{ 'Tüte' if zahlen.get(k.name, 0) == 1 else 'Tüten' }} im Lager</span>
    <button class="neben" style="color:var(--warn)" name="tun" value="weg:{{ loop.index0 }}">Entfernen</button>
  </div>
</div>{% endfor %}
<div class="karte katbearb">
  <label>Neue Kategorie<input name="name_neu" maxlength="24" autocomplete="off" placeholder="z. B. Wildgeflügel"></label>
  <label>Gehört dazu<input name="dazu_neu" autocomplete="off" placeholder="z. B. Ente, Fasan, Gans"></label>
</div>
<button class="gross" name="tun" value="speichern">Speichern</button>
{% if ohne %}<h2>Eigene Kacheln ohne Kategorie</h2>
<div class="karte"><p class="leise" style="margin-top:0">Diese Wildarten passen zu keiner Kategorie und bekommen deshalb automatisch eine eigene Kachel.
  Du kannst sie oben einer Kategorie zuordnen oder hier eine eigene anlegen.</p>
  <div class="zeile" style="flex-wrap:wrap;gap:8px">{% for a in ohne %}<button class="neben" name="tun" value="anlegen:{{ a }}">+ {{ a }}</button>{% endfor %}</div>
</div>{% endif %}
<p style="text-align:center;margin-top:22px"><button class="neben" name="tun" value="standard" data-frage="Alle Kategorien auf den Anfang zurücksetzen?">Auf Standard zurücksetzen</button></p>
</form>
<style>.katbearb label { margin-top:8px; } .katbearb button[name=tun] { min-width:44px; }</style>
"""

    @app.route("/fleisch/kategorien", methods=["GET", "POST"])
    def kategorien_seite():
        vk = app.config["VERKAUF"]
        kat = kategorien.Kategorien(vk)
        if request.method == "POST":
            f = request.form
            liste = []
            i = 0
            while f"name_{i}" in f:
                liste.append({"name": f.get(f"name_{i}", ""), "dazu": f.get(f"dazu_{i}", "").split(",")})
                i += 1
            if f.get("name_neu", "").strip():
                liste.append({"name": f["name_neu"], "dazu": f.get("dazu_neu", "").split(",")})
            tun = f.get("tun", "speichern")
            befehl, _, wert = tun.partition(":")
            meldung = "Gespeichert."
            if befehl in ("hoch", "runter", "weg") and wert.isdigit() and int(wert) < len(liste):
                j = int(wert)
                if befehl == "hoch" and j > 0:
                    liste[j - 1], liste[j] = liste[j], liste[j - 1]
                elif befehl == "runter" and j < len(liste) - 1:
                    liste[j + 1], liste[j] = liste[j], liste[j + 1]
                elif befehl == "weg":
                    meldung = f"„{liste[j]['name'].strip()}“ entfernt. Ihre Tüten bekommen jetzt eigene Kacheln."
                    liste.pop(j)
            elif befehl == "anlegen" and wert:
                liste.append({"name": wert.split()[0], "dazu": [wert]})
                meldung = f"Kategorie „{wert.split()[0]}“ angelegt."
            if befehl == "standard":
                kat.zuruecksetzen()
                return redirect(url_for("kategorien_seite", m="Kategorien zurückgesetzt."), 303)
            try:
                kat.speichern(liste)
            except Fehler as fe:
                return redirect(url_for("kategorien_seite", m=f"Die Kategorie „{fe.info.get('name')}“ gibt es zweimal.", f=1), 303)
            return redirect(url_for("kategorien_seite", m=meldung), 303)
        lager = d.liste(status="lager")
        zahlen = {k["name"]: k["anzahl"] for k in kat.uebersicht(lager)}
        return render_template_string(RAHMEN + KATEGORIEN_SEITE + ENDE, titel="Fleisch-Kategorien", liste=kat.liste(),
                                      zahlen=zahlen, ohne=kat.ohne({p["art"] for p in lager}),
                                      meldung=request.args.get("m"), fehler=request.args.get("f") == "1", **kontext)

    @app.get("/sprache/ki")
    def sprache_ki():
        ordner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
        with open(os.path.join(ordner, "sprache_ki.html"), encoding="utf-8") as f:
            vorlage = RAHMEN + f.read() + ENDE
        with open(os.path.join(ordner, "ki_anweisung.txt"), encoding="utf-8") as f:
            anweisung = f.read().strip()
        return render_template_string(vorlage, titel="Sprachassistent mit KI", anweisung=anweisung, **kontext)

    @app.get("/sicherung")
    def sicherung():
        import sicherung as sich
        vk = app.config["VERKAUF"]
        zuletzt, sfehler = vk.einstellung("sicherung_zuletzt"), vk.einstellung("sicherung_fehler")
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "sicherung.html"),
                  encoding="utf-8") as f:
            vorlage = RAHMEN + f.read() + ENDE
        return render_template_string(vorlage, titel="Sicherung", liste=sich.liste(), zuletzt=zuletzt, sfehler=sfehler,
                                      alter=sich.alter_stunden(zuletzt, d.uhr()), grenze=sich.ALT_STUNDEN,
                                      tage=sich.TAGE, wochen=sich.WOCHEN, monate=sich.MONATE,
                                      meldung=request.args.get("m"), fehler=request.args.get("f") == "1",
                                      **kontext)

    @app.post("/sicherung/jetzt")
    def sicherung_jetzt():
        import sicherung as sich
        try:
            sich.anlegen(d.pfad, jetzt=d.uhr())
            return redirect(url_for("sicherung", m="Gesichert."), 303)
        except Exception as fehler:
            return redirect(url_for("sicherung", m=f"Sicherung fehlgeschlagen: {fehler}", f=1), 303)

    @app.get("/sicherung/datei/<name>")
    def sicherung_datei(name):
        import sicherung as sich
        if name not in {s["name"] for s in sich.liste()}:
            abort(404)
        with open(os.path.join(sich.ORDNER, name), "rb") as q:
            inhalt = q.read()
        return Response(inhalt, mimetype="application/octet-stream",
                        headers={"Content-Disposition": f"attachment; filename={name}"})

    @app.get("/sicherung/download")
    def sicherung_download():
        fd, name = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            d.sicherung(name)
            with open(name, "rb") as q:
                inhalt = q.read()
        finally:
            os.unlink(name)
        return Response(
            inhalt, mimetype="application/octet-stream",
            headers={"Content-Disposition": "attachment; filename=wildkammer.db"},
        )

    import verkauf_web

    verkauf_web.registrieren(app, d, RAHMEN, ENDE, kontext)
    return app


if __name__ == "__main__":
    import einspielen

    try:
        from verkauf import Verkauf as _V
        _erzeugt = {}
        if os.path.exists(os.environ.get("WILDKAMMER_DB", "/data/wildkammer.db")):
            import teile as _t
            _erzeugt[_t.DATEI] = _V(Datenbank(os.environ.get("WILDKAMMER_DB", "/data/wildkammer.db"))).teile_paket()
        _schluessel = zugang.schluessel_laden(os.path.join(os.path.dirname(
            os.environ.get("WILDKAMMER_DB", "/data/wildkammer.db")), "wildkammer-schluessel"))
        print("Wildkammer: Pakete", einspielen.einspielen(version=VERSION, erzeugt=_erzeugt, schluessel=_schluessel))
    except Exception as fehler:  # Das Lager soll auch dann laufen, wenn das Einspielen scheitert
        print("Wildkammer: Pakete nicht eingespielt:", fehler)
    pfad = os.environ.get("WILDKAMMER_DB", "/data/wildkammer.db")
    if einspielen.daten_holen(pfad):
        print("Wildkammer: Daten aus /share übernommen")
    anwendung = erstelle_app(pfad)
    anwendung.config["SCHLUESSEL_PFLICHT"] = einspielen.schluessel_eingespielt(anwendung.config["SCHLUESSEL"])
    try:
        # Notausgang: Die PIN steht auch im Protokoll des Add-ons (nur für Admins sichtbar)
        from verkauf import Verkauf as _V2
        _vk = _V2(Datenbank(pfad))
        if not _vk.einstellung("zugang_pin"):
            _vk.einstellung_setzen("zugang_pin", zugang.pin_neu())
        print("Wildkammer: PIN für Handys (Mehr → Zugang & PIN):", _vk.einstellung("zugang_pin"))
    except Exception as fehler:
        print("Wildkammer: PIN nicht lesbar:", fehler)
    if not anwendung.config["SCHLUESSEL_PFLICHT"]:
        print("Wildkammer: Pakete ohne Schlüssel in Home Assistant – Aufrufe von Home Assistant noch ohne Schlüssel erlaubt")
    try:
        einspielen.daten_ablegen(Datenbank(pfad))
    except Exception as fehler:
        print("Wildkammer: Kopie nach /share fehlgeschlagen:", fehler)
    import erinnerung
    from verkauf import Verkauf

    erinnerung.starten(Verkauf(Datenbank(pfad)))
    from waitress import serve

    serve(anwendung, host="0.0.0.0", port=8099, threads=4)
