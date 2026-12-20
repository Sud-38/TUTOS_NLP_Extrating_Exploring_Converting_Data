"""Acces a data.gov.ma (CKAN 2.9) pour les 3 notebooks.

* Mode LIVE    : appelle https://data.gov.ma/data/api/3/action/...
* Mode OFFLINE : si le portail est injoignable (ou DATAGOV_OFFLINE=1), utilise
                 data/offline_snapshot.json (extrait de 20 jeux de donnees copie
                 de la page de liste du portail) afin que les notebooks restent executables.
"""
import os, re, json, time, html, urllib.request
import requests
import pandas as pd

PORTAL = "https://data.gov.ma"
BASE = PORTAL + "/data/api/3/action"
HERE = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(HERE, "data", "offline_snapshot.json")
UA = {"User-Agent": "Mozilla/5.0 (projet pedagogique NLP; contact: etudiant)"}
_LIVE = None

def is_live():
    global _LIVE
    if _LIVE is None:
        if os.environ.get("DATAGOV_OFFLINE") == "1":
            _LIVE = False
        else:
            try:
                r = requests.get(BASE + "/status_show", headers=UA, timeout=8)
                _LIVE = r.ok and r.json().get("success", False)
            except Exception:
                _LIVE = False
    return _LIVE

def banner():
    if is_live():
        return "MODE LIVE : donnees recuperees en direct depuis " + PORTAL
    return ("MODE HORS-LIGNE : data.gov.ma injoignable depuis cet environnement -> extrait local "
            "data/offline_snapshot.json (20 jeux de donnees reels du portail). "
            "Relancez le notebook avec un acces internet pour travailler sur le catalogue complet.")

def _snap():
    return json.load(open(SNAPSHOT, encoding="utf-8"))

def api(action, **params):
    """Appel de l'API Action CKAN. Retourne le dictionnaire JSON complet (success/result/help)."""
    if is_live():
        r = requests.get(f"{BASE}/{action}", params=params, headers=UA, timeout=30)
        r.raise_for_status()
        return r.json()
    data = _snap()
    if action == "status_show":
        return {"success": True, "result": {"site_title": "offline snapshot"}}
    if action == "package_list":
        names = [d["name"] for d in data]
        lim = int(params.get("limit", len(names)))
        return {"success": True, "result": names[:lim]}
    if action == "package_show":
        for d in data:
            if d["name"] == params["id"]:
                return {"success": True, "result": d}
        return {"success": False, "error": {"message": "Not found"}}
    if action == "package_search":
        q = (params.get("q") or "").lower().strip()
        fq = params.get("fq") or ""
        res = data
        if q and q != "*:*":
            toks = q.split()
            res = [d for d in res if any(t in (d["title"] + " " + d["notes"]).lower() for t in toks)]
        m = re.search(r'res_format:"?(\w+)"?', fq)
        if m:
            f = m.group(1).upper()
            res = [d for d in res if any(r["format"].upper() == f for r in d["resources"])]
        start, rows = int(params.get("start", 0)), int(params.get("rows", 10))
        return {"success": True, "result": {"count": len(res), "results": res[start:start + rows]}}
    raise NotImplementedError(action)

def search_datasets(q="", rows=10, start=0, fq=None):
    p = {"q": q, "rows": rows, "start": start}
    if fq: p["fq"] = fq
    return api("package_search", **p)["result"]["results"]

def _clean(s):
    s = html.unescape(s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[\*#_`>]|\[([^\]]*)\]\([^)]*\)", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()

def load_corpus(n=200):
    """DataFrame (name, title, notes, organization, formats, text) : titres + descriptions des jeux de donnees."""
    pkgs, start = [], 0
    while len(pkgs) < n:
        chunk = search_datasets(q="", rows=min(100, n - len(pkgs)), start=start)
        if not chunk: break
        pkgs += chunk; start += len(chunk)
    rows = []
    for p in pkgs:
        org = (p.get("organization") or {}).get("title", "")
        rows.append({"name": p["name"], "title": _clean(p.get("title")), "notes": _clean(p.get("notes")),
                     "organization": org,
                     "formats": ",".join(sorted({r.get("format", "").upper() for r in p.get("resources", []) if r.get("format")}))})
    df = pd.DataFrame(rows)
    df["text"] = (df["title"] + ". " + df["notes"]).str.strip()
    return df

# ---------- fichiers (PDF / DOCX) ----------
_MAGIC = {"PDF": b"%PDF", "DOCX": b"PK"}

def _make_offline_file(fmt, path):
    data = _snap()
    if fmt.upper() == "PDF":
        from fpdf import FPDF
        pdf = FPDF(); pdf.add_page(); pdf.set_font("Helvetica", size=11)
        enc = lambda s: s.replace("’", "'").encode("latin-1", "replace").decode("latin-1")
        pdf.multi_cell(0, 6, enc("Document de demonstration genere hors-ligne a partir de data.gov.ma\n"))
        for d in data[:6]:
            pdf.multi_cell(0, 6, enc(d["title"] + "\n" + d["notes"] + "\n"))
        pdf.output(path)
    else:
        import docx
        doc = docx.Document(); doc.add_heading("Document de démonstration (généré hors-ligne depuis data.gov.ma)", 1)
        for d in data[:6]:
            doc.add_paragraph(d["title"]); doc.add_paragraph(d["notes"])
        doc.save(path)

def download_resource(fmt, dest_dir="data/raw", max_candidates=15, max_mb=15):
    """Telecharge une ressource data.gov.ma au format fmt (PDF ou DOCX). Retourne un dict (path, source...)."""
    fmt = fmt.upper(); os.makedirs(dest_dir, exist_ok=True)
    path = os.path.join(dest_dir, f"exemple.{fmt.lower()}")
    if is_live():
        for p in search_datasets(fq=f'res_format:"{fmt}"', rows=max_candidates):
            for r in p.get("resources", []):
                if r.get("format", "").upper() == fmt and r.get("url"):
                    try:
                        resp = requests.get(r["url"], headers=UA, timeout=30)
                        if resp.ok and resp.content[:len(_MAGIC[fmt])] == _MAGIC[fmt] and len(resp.content) < max_mb * 2**20:
                            open(path, "wb").write(resp.content)
                            return {"path": path, "source": r["url"], "dataset": p["title"], "live": True}
                    except Exception:
                        continue
    _make_offline_file(fmt, path)
    return {"path": path, "source": "genere localement (hors-ligne)", "dataset": "-", "live": False}

# ---------- pages HTML ----------
def _get(url):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=30).read()

def get_html(name):
    """Page HTML d'un jeu de donnees (https://data.gov.ma/data/fr/dataset/<name>)."""
    if is_live():
        return _get(f"{PORTAL}/data/fr/dataset/{name}")
    d = api("package_show", id=name)["result"]
    res = "".join(f'<li class="resource-item"><a href="{r["url"]}">{r["name"]}</a> <span>{r["format"]}</span></li>' for r in d["resources"])
    return (f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>{d["title"]} - Jeu de données - Portail Open Data</title></head>'
            f'<body><a href="{PORTAL}/data/fr/">Accueil</a><a href="{PORTAL}/data/fr/dataset/">Jeux de données</a>'
            f'<h1>{d["title"]}</h1><div class="notes"><p>{d["notes"]}</p></div>'
            f'<p><b>Licence</b> {d["license_title"]}</p><ul class="resource-list">{res}</ul></body></html>').encode()

def get_listing_html(page=1):
    """Page de liste https://data.gov.ma/data/fr/dataset/?page=N (structure CKAN standard)."""
    if is_live():
        return _get(f"{PORTAL}/data/fr/dataset/?page={page}")
    data = _snap()[(page - 1) * 7: page * 7]
    items = ""
    for d in data:
        lis = "".join(f'<li><a class="label label-default" data-format="{r["format"].lower()}" href="{PORTAL}/data/fr/dataset/{d["name"]}">{r["format"]}</a></li>' for r in d["resources"])
        items += (f'<li class="dataset-item"><div class="dataset-content"><h3 class="dataset-heading">'
                  f'<a href="{PORTAL}/data/fr/dataset/{d["name"]}">{d["title"]}</a></h3><div>{d["notes"]}...</div></div>'
                  f'<ul class="dataset-resources unstyled">{lis}</ul></li>')
    return f'<html><head><title>Jeu de données</title></head><body><ul class="dataset-list unstyled">{items}</ul></body></html>'.encode()

# ---------- pretraitement francais (identique au notebook 2) ----------

import re
import nltk
import simplemma
for _r in ("stopwords", "punkt", "punkt_tab"):
    try:
        nltk.download(_r, quiet=True)
    except Exception:
        pass
from nltk.corpus import stopwords

# Dictionnaire de standardisation (sigles/abreviations frequents sur data.gov.ma)
LOOKUP_DICT = {
    "hcp": "haut commissariat au plan",
    "mef": "ministere economie finances",
    "opcvm": "organismes placement collectif valeurs mobilieres",
    "anrt": "agence nationale reglementation telecommunications",
    "acaps": "autorite controle assurances prevoyance sociale",
    "nb": "nombre",
    "stat": "statistiques",
}
# Mots tres frequents sur le portail mais peu informatifs ("fichier", "presente", ...)
CUSTOM_STOP = {"fichier", "présente", "presente", "ce", "cet", "cette", "niveau", "annuel", "annuelle"}
FR_STOP = set(stopwords.words("french")) | CUSTOM_STOP

def process_text(text, lemmatize=True):
    t = str(text).lower()
    t = re.sub(r"(https?://\S+|www\.\S+)", " url ", t)          # URL -> url
    t = re.sub(r"[\w\.\-]+@[\w\.\-]+", " email ", t)             # emails -> email
    t = re.sub(r"@\w+", " at_user ", t)                          # @user -> at_user
    t = re.sub(r"#(\w+)", r"\1", t)                              # #mot -> mot
    t = re.sub(r"\d+", " ", t)                                   # chiffres
    t = re.sub(r"[’'`]", " ", t)                                 # l'eau -> l eau
    t = re.sub(r"[^\w\s]", " ", t)                               # ponctuation
    t = re.sub(r"\s+", " ", t).strip()
    words = []
    for w in t.split():
        w = LOOKUP_DICT.get(w, w)                                # standardisation
        for sub in w.split():
            if len(sub) > 1 and sub not in FR_STOP:              # stop words
                words.append(simplemma.lemmatize(sub, lang="fr") if lemmatize else sub)
    return " ".join(words)
