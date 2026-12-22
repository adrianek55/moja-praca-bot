import os
import re
import json
import gc
import threading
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
    if len(t) < 6 or any(z in t for z in ZAKAZANE):
        return False
    return any(s in t for s in SLOWA_PRACY)

def wyczysc_link(url: str) -> str:
    return re.sub(r"\?.*$", "", url).strip()

def zapisz_oferty(lista):
    if not lista:
        return 0, []
    nowe, bledy = 0, []
    headers = {
        "apikey": SUPABASE_KEY,
        "Content-Type": "application/json",
        "Prefer": "resolution=ignore-duplicates,return=representation"
    }
    if SUPABASE_KEY.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {SUPABASE_KEY}"

    for i in range(0, len(lista), 50):
        try:
            req = urllib.request.Request(
                f"{SUPABASE_URL}/rest/v1/oferty?on_conflict=link",
                data=json.dumps(lista[i:i + 50]).encode("utf-8"),
                headers=headers,
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                if isinstance(body, list):
                    nowe += len(body)
        except urllib.error.HTTPError as e:
            bledy.append(f"HTTP {e.code}: {e.read().decode('utf-8', errors='ignore')[:120]}")
        except Exception as e:
            bledy.append(str(e)[:120])
    return nowe, bledy
def pobierz_czesc_1(sesja, oferty, debug):
    p = "https://"

    # 1. Pracuj.pl
    try:
        r = sesja.get(p + "www.pracuj.pl/praca/sanok;wp?rd=20", timeout=15)
        debug["pracujpl"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            pobrane = set()
            next_data = soup.find("script", id="__NEXT_DATA__")
            if next_data and next_data.string:
                data = json.loads(next_data.string)
                for q in data.get("props", {}).get("pageProps", {}).get("dehydratedState", {}).get("queries", []):
                    state_data = q.get("state", {}).get("data") if isinstance(q, dict) else None
                    offers = state_data.get("groupedOffers", []) if isinstance(state_data, dict) else []

                    for offer in offers:
                        tytul = offer.get("jobTitle", "").strip()
                        sub = offer.get("offers", [])
                        link = sub[0].get("offerAbsoluteUri", "") if sub else offer.get("offerAbsoluteUri", "")
                        miasto = sub[0].get("displayWorkplace", "Sanok (+20 km)") if sub else "Sanok (+20 km)"
                        if tytul and link and link not in pobrane:
                            pobrane.add(link)
                            oferty.append({
                                "tytul": tytul[:120], "firma": offer.get("companyName", "")[:80],
                                "lokalizacja": miasto, "wynagrodzenie": offer.get("salaryDisplayText") or "Sprawdź w ofercie",
                                "zrodlo": "Pracuj.pl", "link": wyczysc_link(link)
                            })
            if not pobrane:
                for a in soup.find_all("a", href=True):
                    href = a.get("href", "")
                    if ",oferta," not in href:
                        continue
                    h2 = a.find("h2")
                    tytul = re.sub(r"\s+", " ", (h2.get_text(" ", strip=True) if h2 else a.get_text(" ", strip=True))).strip()
                    if len(tytul) > 4 and tytul.lower() not in ["aplikuj szybko", "zobacz ofertę", "superoferta"]:
                        czysty = wyczysc_link(href if href.startswith("http") else f"{p}www.pracuj.pl{href}")
                        if czysty not in pobrane:
                            pobrane.add(czysty)
                            oferty.append({"tytul": tytul[:120], "firma": "", "lokalizacja": "Sanok (+20 km)", "wynagrodzenie": "Sprawdź w ofercie", "zrodlo": "Pracuj.pl", "link": czysty})
    except Exception as e:
        debug["pracujpl_err"] = str(e)[:80]

    # 2. Krosno24.pl
    try:
        dom_k24 = p + "krosno24.pl"
        sesja.get(dom_k24 + "/", timeout=15)
        dodane = set()
        for strona in range(1, 4):
            r = sesja.get(f"{dom_k24}/anonse/kategoria/37?strona={strona}", headers={"Referer": dom_k24 + "/"}, timeout=15)
            debug["krosno24"] = r.status_code
            if r.status_code != 200:
                continue
            linie = [l.strip() for l in BeautifulSoup(r.text, "html.parser").get_text("\n").split("\n") if l.strip()]
            for i, linia in enumerate(linie):
                m_nr = re.search(r"Ogłoszenie nr\s*(\d+)", linia)
                if not m_nr:
                    continue
                czysty = wyczysc_link(f"{dom_k24}/anonse/{m_nr.group(1)}")
                if czysty in dodane:
                    continue
                start_idx = next((j + 1 for j in range(i - 1, -1, -1) if linie[j].startswith("ważne od:") or "wpisz numer strony" in linie[j]), 0)
                blok = linie[start_idx:i]
                tytul = next((el for el in blok if el != "OGŁOSZENIE WYRÓŻNIONE"), "")
                wyn = "Sprawdź w ofercie"
                for k, el in enumerate(blok):
                    if el == "Cena:" and k + 1 < len(blok) and blok[k + 1].strip() not in ["0", "1", "123"]:
                        kw = blok[k + 1].strip()
                        wyn = f"{kw} zł" if kw.replace(" ", "").isdigit() else kw
                        break
                if len(tytul) > 5 and not any(z in tytul.lower() for z in ZAKAZANE):
                    dodane.add(czysty)
                    oferty.append({"tytul": tytul[:120], "firma": "", "lokalizacja": "Krosno / okolice", "wynagrodzenie": wyn, "zrodlo": "Krosno24", "link": czysty})
    except Exception as e:
        debug["krosno24_err"] = str(e)[:80]

    # 3. Lento.pl
    try:
        base_lento = p + "sanok.lento.pl"
        r = sesja.get(base_lento + "/praca/dam-prace.html?radius=15", timeout=15)
        debug["lento"] = r.status_code
        if r.status_code == 200:
            dodane = set()
            lok = ("sanok.", "zagorz.", "besko.", "zarszyn.", "bukowsko.", "lesko.", "brzozow.", "rymanow.", "krosno.")
            for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
                href = a.get("href", "").strip()
                if not re.search(r",\d+\.html", href):
                    continue
                czysty = wyczysc_link(href if href.startswith("http") else f"{base_lento}/{href.lstrip('/')}")
                if not any(m in czysty.lower() for m in lok) or czysty in dodane:
                    continue
                h = a.find(["h2", "h3", "strong"])
                tytul = re.sub(r"\s+", " ", (h.get_text(" ", strip=True) if h else a.get_text(" ", strip=True))).strip()
                if czy_czysta_oferta(tytul):
                    dodane.add(czysty)
                    oferty.append({"tytul": tytul[:120], "firma": "", "lokalizacja": "Sanok (+15 km)", "wynagrodzenie": "Sprawdź w ofercie", "zrodlo": "Lento.pl", "link": czysty})
    except Exception as e:
        debug["lento_err"] = str(e)[:80]

    # 4. eSanok.pl i 5. Sanok24.pl
    for nazwa, domena in [("esanok", p + "esanok.pl"), ("sanok24", p + "sanok24.pl")]:
        try:
            r = sesja.get(f"{domena}/ogloszenia/praca", timeout=15)
            debug[nazwa] = r.status_code
            if r.status_code == 200:
                pobrane = set()
                for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
                    href = a.get("href", "").strip()
                    m = re.search(r"/ogloszenie/(?:[a-z]+/)?(\d{4,})", href)
                    if not m or m.group(1) in pobrane:
                        continue
                    h3 = a.find("h3")
                    tytul = re.sub(r"\s+", " ", (h3.get_text(" ", strip=True) if h3 else a.get_text(" ", strip=True))).strip()
                    if tytul and not tytul.endswith("...") and czy_czysta_oferta(tytul):
                        pobrane.add(m.group(1))
                        czysty = wyczysc_link(href if href.startswith("http") else f"{domena}/{href.lstrip('/')}")
                        oferty.append({"tytul": tytul[:120], "firma": "", "lokalizacja": "Sanok / okolice", "wynagrodzenie": "Sprawdź w ofercie", "zrodlo": nazwa.capitalize(), "link": czysty})
        except Exception as e:
            debug[f"{nazwa}_err"] = str(e)[:80]
def pobierz_czesc_2(sesja, oferty, debug):
    p = "https://"

    # 6. Rzeszowiak.pl
    try:
        dom_rz = p + "www.rzeszowiak.pl"
        sesja.get(dom_rz + "/", timeout=15)
        r = sesja.get(dom_rz + "/Praca-Zatrudnie-3040011151", headers={"Referer": dom_rz + "/"}, timeout=15)
        debug["rzeszowiak"] = r.status_code
        if r.status_code == 200:
            r.encoding = "iso-8859-2"
            tresc = (r.text.split("szukany tekst :", 1)[1] if "szukany tekst :" in r.text else r.text).split("Strona 1 z", 1)[0]
            dodane = set()
            for a in BeautifulSoup(tresc, "html.parser").find_all("a", href=True):
                href, txt = a.get("href", "").strip(), a.get_text(" ", strip=True)
                if not txt or txt.endswith("...") or "czytaj" in txt.lower() or "rozwiń" in txt.lower():
                    continue
                if re.search(r"-\d{7,9}(?:\.html)?$", href.lower()) and "praca-zatrudnie" not in href.lower():
                    czysty = wyczysc_link(href if href.startswith("http") else f"{dom_rz}/{href.lstrip('/')}")
                    tytul = re.sub(r"^\d+\.\s*", "", txt).strip()
                    if czysty not in dodane and len(tytul) > 5 and not any(z in tytul.lower() for z in ZAKAZANE):
                        dodane.add(czysty)
                        oferty.append({"tytul": tytul[:120], "firma": "", "lokalizacja": "Rzeszów / Podkarpacie", "wynagrodzenie": "Sprawdź w ofercie", "zrodlo": "Rzeszowiak", "link": czysty})
    except Exception as e:
        debug["rzeszowiak_err"] = str(e)[:80]

    # 7. Aplikuj.pl
        try:
        base_ap = p + "www.aplikuj.pl"
        dodane = set()
        wykl = ("holandia", "niemcy", "francja", "dania", "belgia", "austria", "€", "euro", "warszawa", "kraków", "wrocław", "poznań", "gdańsk", "katowice", "łódź")
        
        for strona in range(1, 4):
            url = f"{base_ap}/praca/sanok{'/strona-' + str(strona) if strona > 1 else ''}?distance=15"
            r = sesja.get(url, timeout=15)
            debug[f"aplikuj_p{strona}"] = r.status_code
            if r.status_code != 200:
                continue
            
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=re.compile(r"/oferta/\d+/")):
                href = a.get("href", "")
                czysty = wyczysc_link(href if href.startswith("http") else f"{base_ap}/{href.lstrip('/')}")
                if czysty in dodane:
                    continue
    
                # Izolujemy pojedynczy kafelek (cofamy się tylko dopóki w kontenerze jest 1 link do oferty)
                kafelek = a
                for _ in range(4):
                    if kafelek.parent and len(kafelek.parent.find_all("a", href=re.compile(r"/oferta/\d+/"))) == 1:
                        kafelek = kafelek.parent
                    else:
                        break
    
                h3 = kafelek.find("h3") or a
                tytul = re.sub(r"\s+", " ", h3.get_text(" ", strip=True)).strip()
                tk = kafelek.get_text(" | ", strip=True).lower()
    
                if len(tytul) < 5 or any(z in tytul.lower() for z in ZAKAZANE):
                    continue
                if any(w in tk for w in wykl):
                    continue
    
                dodane.add(czysty)
                oferty.append({
                    "tytul": tytul[:120],
                    "firma": "",
                    "lokalizacja": "Sanok / Podkarpackie",
                    "wynagrodzenie": "Sprawdź w ofercie",
                    "zrodlo": "Aplikuj.pl",
                    "link": czysty
                })
except Exception as e:
    debug["aplikuj_err"] = str(e)[:80]


    # 8. Brzozowskie.pl
    dom_brz = p + "brzozowskie.pl"
    dodane_brz = set()
    for nazwa, mid in [("Sanok", "119"), ("Brzozów", "103")]:
        try:
            for strona in range(1, 5):
                r = sesja.get(f"{dom_brz}/?post_type=hp_listing&s=&_category=23&miejscowosc={mid}&paged={strona}", timeout=15)
                debug[f"brzozowskie_{nazwa}_p{strona}"] = r.status_code
                if r.status_code != 200:
                    break
                znal = 0
                for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
                    href = a.get("href", "").strip()
                    if "/oferta/" not in href:
                        continue
                    link = wyczysc_link(href if href.startswith("http") else f"{dom_brz}{href}")
                    nag = a.find(["h2", "h3", "h4"])
                    tytul = (nag.get_text(" ", strip=True) if nag else a.get_text(" ", strip=True)).strip()
                    if link not in dodane_brz and len(tytul) >= 5 and "oferty pracy" not in tytul.lower():
                        dodane_brz.add(link)
                        znal += 1
                        oferty.append({"tytul": tytul[:120], "firma": "", "lokalizacja": nazwa, "wynagrodzenie": "Sprawdź w ofercie", "zrodlo": "Brzozowskie.pl", "link": link})
                if znal == 0:
                    break
        except Exception as e:
            debug[f"brzozowskie_{nazwa}_err"] = str(e)[:80]

def pobierz_wszystko():
    oferty, debug = [], {}
    sesja = cffi_requests.Session(impersonate="chrome")
    pobierz_czesc_1(sesja, oferty, debug)
    pobierz_czesc_2(sesja, oferty, debug)
    lista_unikalnych = list({o["link"]: o for o in oferty if o.get("link")}.values())
    nowe, bledy_zapisu = zapisz_oferty(lista_unikalnych)
    sesja.close()
    return {"status": "ok", "znalezione": len(lista_unikalnych), "nowe": nowe, "portale": debug, "blad": bledy_zapisu}

blokada_scrapowania = threading.Lock()

def uruchom_w_tle():
    try:
        wynik = pobierz_wszystko()
        print("=== RAPORT SCRAPOWANIA ===", flush=True)
        print(json.dumps(wynik, ensure_ascii=False), flush=True)
    except Exception as e:
        print(f"=== BLAD KRYTYCZNY SCRAPOWANIA: {e} ===", flush=True)
    finally:
        gc.collect()
        blokada_scrapowania.release()

@app.route("/")
def home():
    return "Scraper dziala!"

@app.route("/scrape")
def run_scrape():
    if not blokada_scrapowania.acquire(blocking=False):
        return "Scrapowanie juz trwa - pomijam", 200
    threading.Thread(target=uruchom_w_tle, daemon=True).start()
    return "OK - uruchomiono w tle", 200
