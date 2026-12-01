import os
import re
import json
import urllib.request
from curl_cffi import requests as cffi_requests
from bs4 import BeautifulSoup
from flask import Flask

app = Flask(__name__)

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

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

def wyczysc_link(url: str) -> str:
    return re.sub(r"\?.*$", "", url).strip()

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

    try:
        r = cffi_requests.get("https://pracuj.pl", impersonate="chrome", timeout=15)
        debug["pracujpl_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if ",oferta," in href and len(tytul) > 5:
                    link = href if href.startswith("http") else f"https://pracuj.pl{href}"
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Sanok (+20 km)",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Pracuj.pl",
                        "link": wyczysc_link(link)
                    })
    except Exception as e:
        debug["pracujpl_err"] = str(e)

    try:
        pup_headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": "https://praca.gov.pl",
            "Referer": "https://praca.gov.pl/portal/index.cbop"
        }
        payload = {
            "page": 0,
            "size": 30,
            "sort": "dataDodania,desc",
            "powiaty": ["1817"]
        }
        r = cffi_requests.post(
            "https://praca.gov.pl/portal-back/api/v1/oferty/wyszukaj",
            json=payload,
            headers=pup_headers,
            impersonate="chrome",
            timeout=15
        )
        debug["pup_status"] = r.status_code
        if r.status_code == 200 and r.text.strip():
            items = r.json().get("content", [])
            for item in items:
                tytul = (item.get("stanowisko") or "").strip()
                oferta_id = item.get("id")
                miasto = item.get("miejscePracy") or "Powiat sanocki"
                firma = item.get("pracodawca") or "Urząd Pracy"
                placa = item.get("wynagrodzenie") or "Wg oferty PUP"
                if tytul and oferta_id:
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": firma[:100],
                        "lokalizacja": miasto[:80],
                        "wynagrodzenie": str(placa)[:80],
                        "zrodlo": "PUP Sanok",
                        "link": f"https://praca.gov.pl/portal/index.cbop#/szczegolyOferty?id={oferta_id}"
                    })
    except Exception as e:
        debug["pup_err"] = str(e)

    try:
        r = cffi_requests.get("https://krosno24.pl", impersonate="chrome", timeout=15)
        debug["krosno24_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if "anonse/" in href and re.search(r"\d{4,}", href) and len(tytul) > 6:
                    link = href if href.startswith("http") else f"https://krosno24.pl{href}"
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Krosno / okolice",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Krosno24",
                        "link": wyczysc_link(link)
                    })
    except Exception as e:
        debug["krosno24_err"] = str(e)

    try:
        r = cffi_requests.get("https://lento.pl", impersonate="chrome", timeout=15)
        debug["lento_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if ".html" in href and re.search(r",\d+\.html$", href) and czy_czysta_oferta(tytul):
                    link = href if href.startswith("http") else f"https:{href}" if href.startswith("//") else f"https://lento.pl{href}"
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Podkarpackie",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Lento.pl",
                        "link": wyczysc_link(link)
                    })
    except Exception as e:
        debug["lento_err"] = str(e)

    try:
        r = cffi_requests.get("https://gratka.pl", impersonate="chrome", timeout=15)
        debug["gratka_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if "/praca/" in href and re.search(r"/ob/\d+", href) and len(tytul) > 6:
                    link = href if href.startswith("http") else f"https://gratka.pl{href}"
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Podkarpackie",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Gratka.pl",
                        "link": wyczysc_link(link)
                    })
    except Exception as e:
        debug["gratka_err"] = str(e)

    try:
        r = cffi_requests.get("https://esanok.pl", impersonate="chrome", timeout=15)
        debug["esanok_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if "ogloszenia" in href and len(tytul) > 8 and czy_czysta_oferta(tytul):
                    link = href if href.startswith("http") else f"https://esanok.pl{href}"
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Sanok / okolice",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "eSanok",
                        "link": wyczysc_link(link)
                    })
    except Exception as e:
        debug["esanok_err"] = str(e)

    unikalne = {o.get("link"): o for o in oferty if o.get("link")}.values()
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
