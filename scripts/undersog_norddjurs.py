"""Midlertidigt script: åbner Norddjurs Midt-siden i en rigtig browser og gemmer, hvad den ser."""
import os
from playwright.sync_api import sync_playwright

URL = "https://www.norddjursmidtpastorat.dk/gudstjenester"
SKIP = ("image", "font", "css", "javascript", "video")
svar = []

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page()

    def on(r):
        try:
            ct = r.headers.get("content-type", "")
            if any(s in ct for s in SKIP):
                return
            svar.append((r.url, ct, r.text()[:1500]))
        except Exception as e:
            svar.append((r.url, "fejl", str(e)))

    pg.on("response", on)
    pg.goto(URL, wait_until="networkidle", timeout=60000)
    pg.wait_for_timeout(5000)
    rammer = []
    for fr in pg.frames:
        try:
            rammer.append((fr.url, fr.inner_text("body")[:5000]))
        except Exception as e:
            rammer.append((fr.url, "fejl: " + str(e)))
    b.close()

os.makedirs("debug", exist_ok=True)
with open("debug/norddjurs.txt", "w", encoding="utf-8") as f:
    f.write("RAMMER OG SIDETEKST\n")
    for u, t in rammer:
        f.write(f"--- {u}\n{t}\n\n")
    f.write("NETVAERK\n")
    for u, ct, t in svar:
        f.write(f"{u} [{ct}]\n{t}\n\n")
print("Gemt debug/norddjurs.txt")
