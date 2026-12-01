import os
import re
import json
import urllib.request
import requests
from bs4 import BeautifulSoup
from flask import Flask

app = Flask(__name__)

SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
    "Referer": "https://google.pl"
}

ZAKAZANE = [
    "usługi", "uslugi", "wykończeni", "remonty", "remontowo", "malowanie", "układanie", "płytek",
    "kupię", "kupie", "sprzedam", "wynajm", "oddam", "zamieni", "korepetycj", "wypożycz",
    "pole ", "pola ", "działk", "dzialk", "mieszkani", "kawalerka", "dom ", "domy", "garaż", "lokal ",
    "samochod", "auto ", "opel", "audi", "bmw", "vw", "ford", "toyota", "nissan", "peugeot", "opony", "felgi",
    "buty", "szezlong", "fotel", "meble", "rower", "telefon", "mikołaj", "kurtk", "słoik",
    "piła", "elektronarzędzi", "materiały", "narzędzia"
]

SLOWA_PRACY = [
    "praca", "pracownik", "pracownic", "zatrudni", "kierowc", "operator", "maszynist",
    "spawacz", "spawani", "mechanik", "elektromechanik", "elektryk", "ślusarz", "slusarz",
    "kucharz", "kuchni", "sushi", "pizz", "piekarz", "cukiernik", "masarz", "rzeźnik",
    "sprzedawc", "kasjer", "ekspedient", "handlow", "księgow", "ksiegow", "kadrow",
    "magazynier", "magazyn", "kontroler", "specjalist", "monter", "montaż", "serwisant",
    "inżynier", "inzynier", "analityk", "barman", "kelner", "niania", "fryzjer", "barber",
    "kosmetycz", "asystent", "kierownik", "menedżer", "manager", "sekretark", "biurow",
    "laborant", "konserwator", "stolarz", "cieśla", "ciesla", "doradca", "sortowacz",
    "brukarz", "murarz", "dekarz", "hydraulik", "tynkarz", "malarz", "zbrojarz",
    "pomocnik", "sprzątan", "sprzatan", "ochron", "kurier", "dostawc", "zaopatrzeni",
    "szukam pracy", "dam pracę", "dam prace", "etat", "umowa", "produkcj",
    "hurtowni", "sklepie", "ciągnika", "koparki", "autobusu", "kat.", "pielęgniar", "opiekun",
    "recepcjonist", "fizjoterapeut", "farmaceut", "lekarz", "nauczyciel", "wychowawc",
    "informatyk", "programist", "grafik", "logisty", "spedytor", "tokarz", "frezer", "lakiernik", "blacharz"
]

def czy_czysta_oferta(tytul: str) -> bool:
    t = tytul.lower().strip()
    if len(t) < 6:
        return False
    if any(z in t for z in ZAKAZANE):
        return False
    return any(s in t for s in SLOWA_PRACY)

def zapisz_oferty(lista):
    nowe = 0
    headers = {
        "apikey": SUPABASE_KEY,
        "Content-Type": "application/json",
        "Prefer": "resolution=ignore-duplicates,return=representation"
    }
    if SUPABASE_KEY.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {SUPABASE_KEY}"

    for o in lista:
        try:
            req = urllib.request.Request(
                f"{SUPABASE_URL}/rest/v1/oferty?on_conflict=link",
                data=json.dumps(o).encode("utf-8"),
                headers=headers,
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                if isinstance(body, list) and len(body) > 0:
                    nowe += 1
        except Exception as e:
            print("Supabase zapis błąd:", e)
    return nowe

def pobierz_wszystko():
    oferty = []
    debug = {}

    # 1. OLX Praca Podkarpackie (API wewnętrzne OLX)
    try:
        olx_api = "https://olx.pl"
        r = requests.get(olx_api, headers=HEADERS, timeout=15)
        debug["olx_status"] = r.status_code
        data = r.json().get("data", [])
        for item in data:
            tytul = item.get("title", "").strip()
            link = item.get("url", "").split("?")[0]
            miasto = item.get("location", {}).get("city", {}).get("name", "Podkarpackie")
            if tytul and link and czy_czysta_oferta(tytul):
                oferty.append({
                    "tytul": tytul[:120],
                    "firma": "",
                    "lokalizacja": miasto,
                    "wynagrodzenie": "Sprawdź w ofercie",
                    "zrodlo": "OLX",
                    "link": link
                })
    except Exception as e:
        debug["olx_err"] = str(e)

    # 2. Praca.pl Podkarpackie
    try:
        r = requests.get("https://praca.pl", headers=HEADERS, timeout=15)
        debug["pracapl_status"] = r.status_code
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            tytul = a.get_text(" ", strip=True)
            if re.search(r"_\d+\.html$", href) and len(tytul) > 6:
                link = href if href.startswith("http") else f"https://praca.pl{href}"
                oferty.append({
                    "tytul": tytul[:120],
                    "firma": "",
                    "lokalizacja": "Podkarpackie",
                    "wynagrodzenie": "Sprawdź w ofercie",
                    "zrodlo": "Praca.pl",
                    "link": link.split("?")[0]
                })
    except Exception as e:
        debug["pracapl_err"] = str(e)

    # 3. Krosno24.pl (Anonse -> Praca)
    try:
        r = requests.get("https://krosno24.pl", headers=HEADERS, timeout=15)
        debug["krosno24_status"] = r.status_code
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            tytul = a.get_text(" ", strip=True)
            if "anonse/" in href and re.search(r"\d{4,}", href) and len(tytul) > 6:
                link = href if href.startswith("http") else f"https://krosno24.pl{href}"
                oferty.append({
                    "tytul": tytul[:120],
                    "firma": "",
                    "lokalizacja": "Krosno / okolice",
                    "wynagrodzenie": "Sprawdź w ofercie",
                    "zrodlo": "Krosno24",
                    "link": link.split("?")[0]
                })
    except Exception as e:
        debug["krosno24_err"] = str(e)

    # 4. Lento.pl Praca Podkarpackie (Sanok / Krosno / Podkarpacie)
    try:
        r = requests.get("https://lento.pl", headers=HEADERS, timeout=15)
        debug["lento_status"] = r.status_code
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            tytul = a.get_text(" ", strip=True)
            if ".html" in href and re.search(r",\d+\.html$", href) and czy_czysta_oferta(tytul):
                link = href if href.startswith("http") else f"https:{href}" if href.startswith("//") else f"https://lento.pl{href}"
                oferty.append({
                    "tytul": tytul[:120],
                    "firma": "",
                    "lokalizacja": "Podkarpackie",
                    "wynagrodzenie": "Sprawdź w ofercie",
                    "zrodlo": "Lento.pl",
                    "link": link.split("?")[0]
                })
    except Exception as e:
        debug["lento_err"] = str(e)

    # Usuwanie duplikatów po linku przed zapisem
    unikalne = {o["link"]: o for o in oferty}.values()
    lista_unikalnych = list(unikalne)
    nowe = zapisz_oferty(lista_unikalnych)
    return {"znalezione": len(lista_unikalnych), "nowe": nowe, "status_portali": debug}

@app.route("/")
def home():
    return "Scraper dziala!"

@app.route("/scrape")
def run_scrape():
    return pobierz_wszystko()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
