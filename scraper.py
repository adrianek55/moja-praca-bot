import os
import re
import json
import urllib.request
import urllib.error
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
    "piła", "elektronarzędzi", "materiały", "narzędzia", "gotówk", "gotowk", "pożycz", "pozycz", "kredyt", "wieprzowin", "mięso", "mieso",
    "chów", "chow", "jajka", "ziemniak", "budynek", "działka", "nieruchomoś", "sprzedaż"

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
    bledy = []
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
        except urllib.error.HTTPError as e:
            tresc = e.read().decode("utf-8", errors="ignore")
            if len(bledy) < 1:
                # Przycinamy treść błędu do 150 znaków, żeby nie zapchać odpowiedzi!
                bledy.append(f"HTTP {e.code}: {tresc[:150]}")
        except Exception as e:
            if len(bledy) < 1:
                bledy.append(str(e)[:150])
    return nowe, bledy
def pobierz_wszystko():
    oferty = []
    debug = {}

    # 1. Pracuj.pl (Sanok +20 km)
    try:
        r = cffi_requests.get("https://pracuj.pl", impersonate="chrome", timeout=15)
        debug["pracujpl_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            script = soup.find("script", id="__NEXT_DATA__")
            if script and script.string:
                raw = script.string
                for m in re.finditer(r'"jobTitle"\s*:\s*"(?P<title>[^"]+)"[^}]*?"offerAbsoluteUri"\s*:\s*"(?P<link>[^"]+)"', raw):
                    tytul = m.group("title")
                    link = m.group("link")
                    if len(tytul) > 4 and "pracuj.pl" in link:
                        oferty.append({
                            "tytul": tytul.encode("utf-8").decode("unicode_escape")[:120] if "\\u" in tytul else tytul[:120],
                            "firma": "",
                            "lokalizacja": "Sanok (+20 km)",
                            "wynagrodzenie": "Sprawdź w ofercie",
                            "zrodlo": "Pracuj.pl",
                            "link": wyczysc_link(link)
                        })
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

    # 2. Krosno24.pl (Tylko dział Praca)
    try:
        url_krosno = "https://krosno24.pl"
        r = cffi_requests.get(url_krosno, impersonate="chrome", timeout=15)
        debug["krosno24_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                # Sprawdzamy ściśle czy link należy do kategorii /anonse/praca/ i nie zawiera słów zakazanych
                if "/anonse/praca/" in href and re.search(r"\d{4,}", href) and len(tytul) > 6 and not any(z in tytul.lower() for z in ZAKAZANE):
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
        debug["krosno24_err"] = str(e)[:100]

    # 3. Lento.pl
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


    # 4. Gratka.pl
    try:
        r = cffi_requests.get("https://gratka.pl", impersonate="chrome", timeout=15)
        debug["gratka_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if "/praca/" in href and re.search(r"ob[-/]\d+", href) and len(tytul) > 6:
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

    # 5. eSanok.pl
    try:
        r = cffi_requests.get("https://esanok.pl", impersonate="chrome", timeout=15)
        debug["esanok_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if re.search(r"/\d{4,}-", href) and len(tytul) > 8 and not any(z in tytul.lower() for z in ZAKAZANE):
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
 # 6. Podkarpacie24.pl (Sanok / Bieszczady / region - ogłoszenia praca)
    try:
        url_p24 = "https://podkarpacie24.pl"
        r = cffi_requests.get(url_p24, impersonate="chrome", timeout=15)
        debug["p24_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if "/ogloszenia/" in href and re.search(r"/\d{4,}", href) and len(tytul) > 6 and not any(z in tytul.lower() for z in ZAKAZANE):
                    link = href if href.startswith("http") else f"https://podkarpacie24.pl{href}"
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Sanok / Podkarpacie",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Podkarpacie24",
                        "link": wyczysc_link(link)
                    })
    except Exception as e:
        debug["p24_err"] = str(e)[:100]
        # 7. Sanok24.pl (Ogłoszenia - Praca)
    try:
        url_sanok24 = "https://sanok24.pl/ogloszenia/praca/"
        r = cffi_requests.get(url_sanok24, impersonate="chrome", timeout=15)
        debug["sanok24_status"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                # Na Sanok24 tytuł ogłoszenia często siedzi w nagłówku h3 wewnątrz linku
                h3 = a.find("h3")
                tytul = h3.get_text(" ", strip=True) if h3 else a.get_text(" ", strip=True)
                if "/ogloszenie/" in href and re.search(r"/\d{4,}/?", href) and len(tytul) > 5 and not any(z in tytul.lower() for z in ZAKAZANE):
                    link = href if href.startswith("http") else f"https://sanok24.pl{href}"
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Sanok / okolice",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Sanok24",
                        "link": wyczysc_link(link)
                    })
    except Exception as e:
        debug["sanok24_err"] = str(e)[:100]

    # 8. Rzeszowiak.pl (Praca - Zatrudnię oraz Zatrudnię dodatkowa)
    try:
        urls_rzeszowiak = [
            "https://www.rzeszowiak.pl/Praca-Zatrudnie-3040011155",
            "https://www.rzeszowiak.pl/Praca-Zatrudnie---dodatkowa-1400011155"
        ]
        for url_rz in urls_rzeszowiak:
            r = cffi_requests.get(url_rz, impersonate="chrome", timeout=15)
            debug["rzeszowiak_status"] = r.status_code
            if r.status_code == 200:
                r.encoding = "iso-8859-2"
                soup = BeautifulSoup(r.text, "html.parser")
                for a in soup.find_all("a", href=True):
                    href = a.get("href", "")
                    tytul = a.get_text(" ", strip=True)
                    # Ignorujemy przyciski nawigacji i linki kategorii, łapiemy konkretne ogłoszenia
                    if tytul.lower() in ["+ rozwiń", "+ czytaj więcej", "zobacz", "następna »"]:
                        continue
                    if re.search(r"\d{6,}", href) and not any(x in href.lower() for x in ["3040011155", "1400011155", ".jpg", ".png", ".gif"]) and len(tytul) > 6 and not any(z in tytul.lower() for z in ZAKAZANE):
                        link = href if href.startswith("http") else f"https://www.rzeszowiak.pl{href}" if href.startswith("/") else f"https://www.rzeszowiak.pl/{href}"
                        oferty.append({
                            "tytul": tytul[:120],
                            "firma": "",
                            "lokalizacja": "Rzeszów / Podkarpacie",
                            "wynagrodzenie": "Sprawdź w ofercie",
                            "zrodlo": "Rzeszowiak",
                            "link": wyczysc_link(link)
                        })
    except Exception as e:
        debug["rzeszowiak_err"] = str(e)[:100]
    unikalne = {o.get("link"): o for o in oferty if o.get("link")}.values()
    lista_unikalnych = list(unikalne)
    nowe, bledy_zapisu = zapisz_oferty(lista_unikalnych)
    return {"znalezione": len(lista_unikalnych), "nowe": nowe, "bledy_zapisu": bledy_zapisu, "status_portali": debug}

@app.route("/scrape")
def run_scrape():
    wynik = pobierz_wszystko()
    return {
        "status": "ok",
        "znalezione": wynik.get("znalezione", 0),
        "nowe": wynik.get("nowe", 0),
        "portale": wynik.get("status_portali", {}),
        "blad": wynik.get("bledy_zapisu", [])
    }
