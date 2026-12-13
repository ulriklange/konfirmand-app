#!/usr/bin/env python3
"""Henter gudstjenester fra kirkernes sider og gemmer dem i gudstjenester.json."""
import datetime
import json
import re
import sys
import urllib.request
from urllib.parse import urljoin

from bs4 import BeautifulSoup

UA = {"User-Agent": "Mozilla/5.0 (konfirmand-app; GitHub Actions)"}
MAANED = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "maj": 5, "jun": 6,
          "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dec": 12}


def hent(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def tekst(el):
    t = el.get_text(" ").replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", t).strip()


# ---------- Midtdjurs ----------
LINK_MIDT = 'a[href*="/begivenhed/"]'


def parse_midt(soup):
    ud, set_ = [], set()
    for a in soup.select(LINK_MIDT):
        h = a["href"]
        m = re.search(r"begivenhed/(\d\d)-(\d\d)-(\d{4})-", h)
        if not m or h in set_:
            continue
        set_.add(h)
        c = a
        while True:
            p = c.parent
            if "v/" in tekst(c) or p is None or p.name in ("body", "html", "[document]"):
                break
            if len(p.select(LINK_MIDT)) > 1:
                break
            c = p
        tx = tekst(c)
        hd = c.find(["h1", "h2", "h3", "h4"])
        titel = tekst(hd) if hd else (a.get("title") or "Gudstjeneste")
        tm = re.search(r"kl\.?\s*(\d{1,2})[:.](\d{2})", tx)
        rest = re.sub(r"\d{1,2}\.?\s+[A-Za-zæøå]+\.?\s+kl\.?\s*\d{1,2}[:.]\d{2}", "", tx, count=1)
        rest = rest.replace(titel, "", 1).strip()
        pm = re.match(r"^(.*?)\s*v/\s*(.+)$", rest)
        ud.append({
            "d": f"{m[3]}-{m[2]}-{m[1]}",
            "t": f"{int(tm[1]):02d}:{tm[2]}" if tm else "10:00",
            "title": titel,
            "church": pm[1].strip() if pm else rest,
            "p": pm[2].strip() if pm else "",
            "tel": "",
        })
    return ud


def find_tels(soup):
    t = re.sub(r"[\s\u00a0]+", " ", soup.get_text(" "))
    ud = {}
    for m in re.finditer(r"Sognepræst\s*([A-ZÆØÅ][^\d]*?)\s*Telefon\s*(\d{2}\s?\d{2}\s?\d{2}\s?\d{2})", t):
        ud[m[1].strip()] = re.sub(r"\s", "", m[2])
    return ud


def midtdjurs():
    start = "https://www.midtdjurskirkerne.dk/kalender/gudstjenester"
    sider, ud, tels, i = [start], [], {}, 0
    while i < len(sider) and i < 8:
        soup = BeautifulSoup(hent(sider[i]), "html.parser")
        ud += parse_midt(soup)
        tels.update(find_tels(soup))
        for a in soup.find_all("a", href=True):
            h = urljoin(sider[i], a["href"])
            if re.fullmatch(r"\d{1,2}|Næste|›|»", tekst(a)) and h.startswith(start) and h not in sider:
                sider.append(h)
        i += 1
    for e in ud:
        e["tel"] = tels.get(e["p"], "")
    return ud


# ---------- Syddjurs Provsti ----------
def syddjurs():
    soup = BeautifulSoup(hent("https://provsti.dk/syddjurs/kalender"), "html.parser")
    i_dag = datetime.date.today()
    ud, set_ = [], set()
    pat = (r"^(\d{1,2})\s+([A-Za-zæøå]{3})\S*\s+(.+?)\s+kl\.?\s*(\d{1,2})[:.](\d{2})"
           r"(?:\s*-\s*\d{1,2}[:.]\d{2})?\s*(.*)$")
    for a in soup.select('a[href*="/kalender/event/"]'):
        h = a["href"]
        if h in set_:
            continue
        set_.add(h)
        m = re.match(pat, tekst(a))
        if not m or m[2].lower() not in MAANED:
            continue
        try:
            d = datetime.date(i_dag.year, MAANED[m[2].lower()], int(m[1]))
            if d < i_dag - datetime.timedelta(days=60):
                d = d.replace(year=d.year + 1)
        except ValueError:
            continue
        mid = m[3]
        km = re.search(r"((?:Marie Magdalene |Sct\. )?[A-ZÆØÅ][\wæøåÆØÅ\-]*) (?:Kirke|Kapel)$", mid)
        church = km[0] if km else mid
        titel = (mid[:km.start()].strip() if km else "") or "Gudstjeneste"
        ud.append({"d": d.isoformat(), "t": f"{int(m[4]):02d}:{m[5]}", "title": titel,
                   "church": church, "p": m[6].strip(), "tel": ""})
    return ud


# ---------- Norddjurs Midt (ChurchDesk-widget) ----------
DAGE = "Mandag|Tirsdag|Onsdag|Torsdag|Fredag|Lørdag|Søndag"
MND = {"januar": 1, "februar": 2, "marts": 3, "april": 4, "maj": 5, "juni": 6,
       "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11, "december": 12}
CD = ("https://widget.churchdesk.com/da/w/2388/event/dQVGSJogsSrK/{}/1422990/-/-/-/-/-/or/list"
      "?frameId=dQVGSJogsSrK-1&excludeId=")
CD_PAT = re.compile(
    r"\b[A-ZÆØÅ]{3,4}\.\s+\d{1,2}\s+(.+?)\s+(?:" + DAGE + r")\s+(\d{1,2})\.\s+([a-zæøå]+)\s+(\d{4}),"
    r"\s+kl\.\s*(\d{1,2})[:.](\d{2})\s*(.*)$")


def parse_cd(soup):
    ud = []
    for a in soup.find_all("a", href=True):
        m = CD_PAT.search(tekst(a))
        if not m or m[3].lower() not in MND:
            continue
        rest = m[7].strip()
        km = re.search(r"(?i)\b(kirke|kapel|sognehus|sognegård|præstegård)\b", rest)
        church, p = (rest[:km.end()].strip(), rest[km.end():].strip()) if km else (rest, "")
        ud.append({"d": f"{m[4]}-{MND[m[3].lower()]:02d}-{int(m[2]):02d}",
                   "t": f"{int(m[5]):02d}:{m[6]}", "title": m[1].strip(),
                   "church": church, "p": p, "tel": ""})
    return ud


def norddjurs():
    ud, set_ = [], set()
    for side in range(1, 13):
        ny = [e for e in parse_cd(BeautifulSoup(hent(CD.format(side)), "html.parser"))
              if (e["d"], e["t"], e["title"], e["church"]) not in set_]
        if not ny:
            break
        for e in ny:
            set_.add((e["d"], e["t"], e["title"], e["church"]))
        ud += ny
    return ud


OMRAADER = {"midtdjurs": ("Midtdjurs", midtdjurs),
            "syddjurs": ("Syddjurs Provsti", syddjurs),
            "norddjurs": ("Norddjurs Midt", norddjurs)}


def main():
    try:
        gammel = json.load(open("gudstjenester.json", encoding="utf-8"))
    except Exception:
        gammel = {}
    ny = {"opdateret": datetime.date.today().isoformat(), "omraader": {}}
    for key, (navn, fn) in OMRAADER.items():
        try:
            liste = fn()
        except Exception as e:
            print("FEJL", navn, e)
            liste = []
        print(navn, "->", len(liste), "gudstjenester")
        if not liste:
            liste = gammel.get("omraader", {}).get(key, {}).get("gudstjenester", [])
            print("  beholder", len(liste), "fra sidste kørsel")
        liste.sort(key=lambda e: (e["d"], e["t"]))
        ny["omraader"][key] = {"navn": navn, "gudstjenester": liste}
    if not any(o["gudstjenester"] for o in ny["omraader"].values()):
        print("Ingen gudstjenester fundet nogen steder")
        sys.exit(1)
    with open("gudstjenester.json", "w", encoding="utf-8") as f:
        json.dump(ny, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
