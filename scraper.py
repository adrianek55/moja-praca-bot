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
    "posiadłość", "posiadlosc", "hala ", "hali", "biura", "biuro", "stancj", "pokój", "pokoj", "nocleg",
    "samochod", "auto ", "opel", "audi", "bmw", "vw", "ford", "toyota", "nissan", "peugeot", "opony", "felgi",
    "buty", "szezlong", "fotel", "meble", "stolik", "rower", "telefon", "mikołaj", "kurtk", "słoik",
    "piła", "elektronarzędzi", "materiały", "narzędzia", "gotówk", "gotowk", "pożycz", "pozycz", "kredyt",
    "wieprzowin", "mięso", "mieso", "chów", "chow", "jajka", "ziemniak", "budynek", "działka", "nieruchomoś", "sprzedaż",
    "zaginął", "zaginal", "zaginion", "pies", "psa", "kot ", "kota", "adopcj",
    "czytaj", "rozwiń", "rozwin", "zobacz", "następna", "szukam pracy"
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
    "dam pracę", "dam prace", "etat", "umowa", "produkcj",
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
        debug["pracujpl"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for h2 in soup.find_all("h2"):
                a = h2.find("a", href=True)
                if not a:
                    a = h2.find_parent("a", href=True)
                if a:
                    href = a.get("href", "")
                    tytul = h2.get_text(" ", strip=True)
                    if ",oferta," in href and len(tytul) > 4:
                        link = href if href.startswith("http") else f"https://pracuj.pl{href}"
                        oferty.append({
                            "tytul": tytul[:120],
                            "firma": "",
                            "lokalizacja": "Sanok (+20 km)",
                            "wynagrodzenie": "Sprawdź w ofercie",
                            "zrodlo": "Pracuj.pl",
                            "link": wyczysc_link(link)
                        })
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if ",oferta," in href and len(tytul) > 5 and tytul.lower() not in ["aplikuj szybko", "zobacz ofertę"]:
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
        debug["pracujpl_err"] = str(e)[:100]

    # 2. Krosno24.pl
    try:
        r = cffi_requests.get("https://krosno24.pl", impersonate="chrome", timeout=15)
        debug["krosno24"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                tytul = a.get_text(" ", strip=True)
                if "/anonse/praca/" in href and re.search(r"\d{4,}", href) and czy_czysta_oferta(tytul):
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

    # 3. Lento.pl (Oferty pracy Sanok +15 km)
    try:
        headers_lento = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "pl-PL,pl;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://google.pl",
            "Upgrade-Insecure-Requests": "1"
        }
        url_lento = "https://sanok.lento.pl/praca/dam-prace.html?radius=15"
        r = cffi_requests.get(url_lento, headers=headers_lento, impersonate="chrome124", timeout=15)
        debug["lento"] = r.status_code
        
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            dodane_lento = set()
            for a in soup.find_all("a", href=True):
                href = a.get("href", "").strip()
                tytul = a.get_text(" ", strip=True)
                if ".html" in href and re.search(r",\d+\.html$", href) and czy_czysta_oferta(tytul):
                    # Pomijamy ogólnopolskie ogłoszenia promowane (np. Piaseczno, Gdynia)
                    karta = a.parent
                    tekst_karty = karta.get_text(" ", strip=True).lower() if karta else ""
                    if "promowane" in tekst_karty and "cała polska" in tekst_karty:
                        continue
                        
                    link = href if href.startswith("http") else f"https:{href}" if href.startswith("//") else f"https://sanok.lento.pl{href}"
                    link = wyczysc_link(link)
                    if link in dodane_lento:
                        continue
                    dodane_lento.add(link)
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Sanok / okolice",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Lento.pl",
                        "link": link
                    })
    except Exception as e:
        debug["lento_err"] = str(e)[:100]

    # 4. eSanok.pl
    try:
        r = cffi_requests.get("https://esanok.pl", impersonate="chrome", timeout=15)
        debug["esanok"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                h3 = a.find("h3")
                tytul = h3.get_text(" ", strip=True) if h3 else a.get_text(" ", strip=True)
                if "/ogloszenie/" in href and re.search(r"/\d{4,}/?", href) and czy_czysta_oferta(tytul):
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
        debug["esanok_err"] = str(e)[:100]
    # 5. Sanok24.pl
    try:
        r = cffi_requests.get("https://sanok24.pl", impersonate="chrome", timeout=15)
        debug["sanok24"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                h3 = a.find("h3")
                tytul = h3.get_text(" ", strip=True) if h3 else a.get_text(" ", strip=True)
                if "/ogloszenie/" in href and re.search(r"/\d{4,}/?", href) and czy_czysta_oferta(tytul):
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

    # 6. Rzeszowiak.pl
    try:
        sesja_rz = cffi_requests.Session(impersonate="chrome")
        r_start = sesja_rz.get("https://rzeszowiak.pl", timeout=15)
        debug["rzeszowiak"] = r_start.status_code
        if r_start.status_code == 200:
            r_start.encoding = "iso-8859-2"
            soup_start = BeautifulSoup(r_start.text, "html.parser")
            url_zatrudnie = ""
            for a in soup_start.find_all("a", href=True):
                href = a.get("href", "").strip()
                if "praca-zatrudnie-" in href.lower() and "dodatkowa" not in href.lower():
                    url_zatrudnie = href if href.startswith("http") else f"https://rzeszowiak.pl{href}" if href.startswith("/") else f"https://rzeszowiak.pl{href}"
                    break

            if url_zatrudnie:
                r = sesja_rz.get(
                    url_zatrudnie,
                    headers={"Referer": "https://rzeszowiak.pl"},
                    timeout=15
                )
                if r.status_code == 200:
                    r.encoding = "iso-8859-2"
                    if "Sortuj wg" in r.text:
                        tresc_listy = r.text.split("Sortuj wg", 1)[-1]
                        soup_lista = BeautifulSoup(tresc_listy, "html.parser")

                        for a in soup_lista.find_all("a", href=True):
                            href = a.get("href", "").strip()
                            tekst_linku = a.get_text(" ", strip=True).lower()
                            if "czytaj" in tekst_linku:
                                m = re.search(r"(?:^|/)([a-z0-9-]+)-(\d{7,9})$", href.lower())
                                if m:
                                    slug = m.group(1)
                                    tytul = slug.replace("-", " ").strip().capitalize()
                                    if len(tytul) > 5 and not any(z in tytul.lower() for z in ZAKAZANE):
                                        link = href if href.startswith("http") else f"https://rzeszowiak.pl{href}" if href.startswith("/") else f"https://rzeszowiak.pl{href}"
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

    # 7. Aplikuj.pl (Sanok i okolice - bez wyjazdów za granicę)
    try:
        url_aplikuj = "https://aplikuj.pl"
        r = cffi_requests.get(url_aplikuj, impersonate="chrome", timeout=15)
        debug["aplikuj"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            for h3 in soup.find_all("h3"):
                a = h3.find("a", href=True)
                if not a:
                    a = h3.find_parent("a", href=True)
                if a:
                    href = a.get("href", "")
                    tytul = h3.get_text(" ", strip=True)
                    kafelek = h3.find_parent(["li", "article", "div"])
                    tekst_kafelka = kafelek.get_text(" ", strip=True).lower() if kafelek else tytul.lower()
                    if any(kraj in tekst_kafelka for kraj in ["holandia", "niemcy", "francja", "€", "euro"]):
                        continue
                    if "/praca/" in href and len(tytul) > 4 and not any(z in tytul.lower() for z in ZAKAZANE):
                        link = href if href.startswith("http") else f"https://aplikuj.pl{href}"
                        oferty.append({
                            "tytul": tytul[:120],
                            "firma": "",
                            "lokalizacja": "Sanok / Podkarpackie",
                            "wynagrodzenie": "Sprawdź w ofercie",
                            "zrodlo": "Aplikuj.pl",
                            "link": wyczysc_link(link)
                        })
    except Exception as e:
        debug["aplikuj_err"] = str(e)[:100]

    # 8. Brzozowskie.pl (Oferty pracy Sanok - bezpośredni link z filtrami)
    try:
        url_brz = "https://brzozowskie.pl/?post_type=hp_listing&s=&_category=23&miejscowosc=119"
        r = cffi_requests.get(url_brz, impersonate="chrome", timeout=15)
        debug["brzozowskie"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            dodane = set()
            for a in soup.find_all("a", href=True):
                href = a.get("href", "").strip()
                if "/oferta/" not in href:
                    continue
                link = wyczysc_link(href if href.startswith("http") else f"https://brzozowskie.pl{href}")
                if link in dodane:
                    continue
                naglowek = a.find(["h2", "h3", "h4"])
                tytul = naglowek.get_text(" ", strip=True) if naglowek else a.get_text(" ", strip=True)
                if len(tytul) < 5 or "oferty pracy" in tytul.lower():
                    continue
                dodane.add(link)
                oferty.append({
                    "tytul": tytul[:120],
                    "firma": "",
                    "lokalizacja": "Sanok",
                    "wynagrodzenie": "Sprawdź w ofercie",
                    "zrodlo": "Brzozowskie.pl",
                    "link": link
                })
    except Exception as e:
        debug["brzozowskie_err"] = str(e)[:100]

    unikalne = {o.get("link"): o for o in oferty if o.get("link")}.values()
    lista_unikalnych = list(unikalne)
    nowe, bledy_zapisu = zapisz_oferty(lista_unikalnych)
    return {
        "status": "ok",
        "znalezione": len(lista_unikalnych),
        "nowe": nowe,
        "portale": debug,
        "blad": bledy_zapisu
    }

@app.route("/")
def home():
    return "Scraper dziala!"

@app.route("/scrape")
def run_scrape():
    return pobierz_wszystko()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
