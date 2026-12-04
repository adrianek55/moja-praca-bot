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

    import json # upewnij się, że masz to na górze pliku

# 1. Pracuj.pl (Sanok +20 km)
    try:
        url_pracuj = "https://www.pracuj.pl/praca/sanok;wp?rd=20"
        r = cffi_requests.get(url_pracuj, impersonate="chrome", timeout=15)
        debug["pracujpl"] = r.status_code
        
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            pobrane_linki_pracuj = set()
            
            # METODA 1: Wyciąganie bezpośrednio z danych Next.js (najpewniejsza + daje firmę i zarobki)
            next_data = soup.find("script", id="__NEXT_DATA__")
            if next_data and next_data.string:
                try:
                    data = json.loads(next_data.string)
                    # Szukamy listy ofert w strukturze JSON Pracuj.pl
                    queries = data.get("props", {}).get("pageProps", {}).get("dehydratedState", {}).get("queries", [])
                    for q in queries:
                        state_data = q.get("state", {}).get("data") if isinstance(q, dict) else None
                        offers = state_data.get("groupedOffers", []) if isinstance(state_data, dict) else []
                        for offer in offers:
                            tytul = offer.get("jobTitle", "").strip()
                            firma = offer.get("companyName", "").strip()
                            wynagrodzenie = offer.get("salaryDisplayText") or "Sprawdź w ofercie"
                            
                            # Oferta może mieć kilka lokalizacji/linków
                            sub_offers = offer.get("offers", [])
                            if sub_offers:
                                link = sub_offers[0].get("offerAbsoluteUri", "")
                                miasto = sub_offers[0].get("displayWorkplace", "Sanok (+20 km)")
                            else:
                                link = offer.get("offerAbsoluteUri", "")
                                miasto = "Sanok (+20 km)"

                            if tytul and link and link not in pobrane_linki_pracuj:
                                czysty_link = wyczysc_link(link)
                                pobrane_linki_pracuj.add(link)
                                oferty.append({
                                    "tytul": tytul[:120],
                                    "firma": firma[:80],
                                    "lokalizacja": miasto,
                                    "wynagrodzenie": wynagrodzenie,
                                    "zrodlo": "Pracuj.pl",
                                    "link": czysty_link
                                })
                                print(f"PRACUJ.PL POBRANO (JSON): {tytul} ({firma}) -> {czysty_link}", flush=True)
                except Exception as json_err:
                    debug["pracuj_json_err"] = str(json_err)[:80]

            # METODA 2 (Zapasowa): Parsowanie HTML, jeśli metoda 1 nic nie znalazła
            if not pobrane_linki_pracuj:
                for a in soup.find_all("a", href=True):
                    href = a.get("href", "")
                    if ",oferta," not in href:
                        continue
                        
                    # Szukamy tytułu w h2 wewnątrz linku lub w tekście samego linku
                    h2 = a.find("h2")
                    tytul = h2.get_text(" ", strip=True) if h2 else a.get_text(" ", strip=True)
                    tytul = re.sub(r"\s+", " ", tytul).strip()

                    if len(tytul) > 4 and tytul.lower() not in ["aplikuj szybko", "zobacz ofertę", "superoferta"]:
                        link = href if href.startswith("http") else f"https://www.pracuj.pl{href}"
                        czysty_link = wyczysc_link(link)
                        if czysty_link not in pobrane_linki_pracuj:
                            pobrane_linki_pracuj.add(czysty_link)
                            oferty.append({
                                "tytul": tytul[:120],
                                "firma": "",
                                "lokalizacja": "Sanok (+20 km)",
                                "wynagrodzenie": "Sprawdź w ofercie",
                                "zrodlo": "Pracuj.pl",
                                "link": czysty_link
                            })
                            print(f"PRACUJ.PL POBRANO (HTML): {tytul} -> {czysty_link}", flush=True)

    except Exception as e:
        debug["pracujpl_err"] = str(e)[:100]


                        # 2. Krosno24.pl
    try:
        s = chr(47)
        domena_k24 = f"https:{s}{s}krosno24.pl"
        sesja_k24 = cffi_requests.Session(impersonate="chrome")
        sesja_k24.get(f"{domena_k24}{s}", timeout=15)
        dodane_linki_k24 = set()

        for nr_strony in range(1, 4):
            url_k24 = f"{domena_k24}{s}anonse{s}kategoria{s}37?strona={nr_strony}"
            r = sesja_k24.get(
                url_k24,
                headers={"Referer": f"{domena_k24}{s}"},
                timeout=15
            )
            debug["krosno24"] = r.status_code
            if r.status_code != 200:
                continue

            soup_k24 = BeautifulSoup(r.text, "html.parser")
            linie = [l.strip() for l in soup_k24.get_text("\n").split("\n") if l.strip()]

            for i, linia in enumerate(linie):
                m_nr = re.search(r"Ogłoszenie nr\s*(\d+)", linia)
                if not m_nr:
                    continue

                numer_ogl = m_nr.group(1)
                czysty_link = wyczysc_link(f"{domena_k24}{s}anonse{s}{numer_ogl}")
                if czysty_link in dodane_linki_k24:
                    continue

                start_idx = 0
                for j in range(i - 1, -1, -1):
                    if linie[j].startswith("ważne od:") or "wpisz numer strony, do której chcesz przejść" in linie[j]:
                        start_idx = j + 1
                        break

                blok = linie[start_idx:i]
                if not blok:
                    continue

                tytul = ""
                for element in blok:
                    if element != "OGŁOSZENIE WYRÓŻNIONE":
                        tytul = element
                        break

                wynagrodzenie = "Sprawdź w ofercie"
                for k, element in enumerate(blok):
                    if element == "Cena:" and k + 1 < len(blok):
                        kwota = blok[k + 1].strip()
                        if kwota and kwota not in ["0", "1", "123"]:
                            wynagrodzenie = f"{kwota} zł" if kwota.replace(" ", "").isdigit() else kwota
                        break

                if tytul and len(tytul) > 5 and not any(z in tytul.lower() for z in ZAKAZANE):
                    dodane_linki_k24.add(czysty_link)
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Krosno / okolice",
                        "wynagrodzenie": wynagrodzenie,
                        "zrodlo": "Krosno24",
                        "link": czysty_link
                    })
                    print(f"KROSNO24 [str.{nr_strony}] POBRANO: {tytul} ({wynagrodzenie}) -> {czysty_link}", flush=True)

    except Exception as e:
        debug["krosno24_err"] = str(e)[:100]


    # 3. Lento.pl (Sanok +15 km - tylko lokalne oferty, bez promowanych z całej Polski)
    try:
        base_lento = "https://" + "sanok.lento.pl"
        url_lento = base_lento + "/praca/dam-prace.html?radius=15"
        r = cffi_requests.get(url_lento, impersonate="chrome", timeout=15)
        debug["lento"] = r.status_code

        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            dodane_lento = set()
            lokalne_subdomeny = (
                "sanok.", "zagorz.", "besko.", "zarszyn.", 
                "bukowsko.", "lesko.", "brzozow.", "rymanow.", "krosno."
            )

            for a in soup.find_all("a", href=True):
                href = a.get("href", "").strip()
                if not re.search(r",\d+\.html", href):
                    continue

                link = href if href.startswith("http") else f"{base_lento}/{href.lstrip('/')}"
                czysty_link = wyczysc_link(link)

                if not any(miasto in czysty_link.lower() for miasto in lokalne_subdomeny):
                    continue

                if czysty_link in dodane_lento:
                    continue

                h = a.find(["h2", "h3", "strong"])
                tytul = h.get_text(" ", strip=True) if h else a.get_text(" ", strip=True)
                tytul = re.sub(r"\s+", " ", tytul).strip()

                if tytul and len(tytul) >= 5 and czy_czysta_oferta(tytul):
                    dodane_lento.add(czysty_link)
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Sanok (+15 km)",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Lento.pl",
                        "link": czysty_link
                    })
                    print(f"LENTO POBRANO: {tytul} -> {czysty_link}", flush=True)
    except Exception as e:
        debug["lento_err"] = str(e)[:100]






            # 4. eSanok.pl
    try:
        r = cffi_requests.get("https://esanok.pl/ogloszenia/praca", impersonate="chrome", timeout=15)
        debug["esanok"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            pobrane_id_es = set()
            
            for a in soup.find_all("a", href=True):
                href = a.get("href", "").strip()
                m = re.search(r"/ogloszenie/(?:[a-z]+/)?(\d{4,})", href)
                if not m:
                    continue

                ogloszenie_id = m.group(1)
                if ogloszenie_id in pobrane_id_es:
                    continue

                h3 = a.find("h3")
                tytul = h3.get_text(" ", strip=True) if h3 else a.get_text(" ", strip=True)
                tytul = re.sub(r"\s+", " ", tytul).strip()

                if tytul and not tytul.endswith("...") and czy_czysta_oferta(tytul):
                    pobrane_id_es.add(ogloszenie_id)
                    link = href if href.startswith("http") else f"https://esanok.pl/{href.lstrip('/')}"
                    czysty_link = wyczysc_link(link)
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Sanok / okolice",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "eSanok",
                        "link": czysty_link
                    })
                    print(f"ESANOK POBRANO: {tytul} -> {czysty_link}", flush=True)
    except Exception as e:
        debug["esanok_err"] = str(e)[:100]


    # 5. Sanok24.pl
    try:
        r = cffi_requests.get("https://sanok24.pl/ogloszenia/praca/", impersonate="chrome", timeout=15)
        debug["sanok24"] = r.status_code
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            pobrane_id_s24 = set()
            
            for a in soup.find_all("a", href=True):
                href = a.get("href", "").strip()
                m = re.search(r"/ogloszenie/(?:[a-z]+/)?(\d{4,})", href)
                if not m:
                    continue

                ogloszenie_id = m.group(1)
                if ogloszenie_id in pobrane_id_s24:
                    continue

                h3 = a.find("h3")
                tytul = h3.get_text(" ", strip=True) if h3 else a.get_text(" ", strip=True)
                tytul = re.sub(r"\s+", " ", tytul).strip()

                if tytul and not tytul.endswith("...") and czy_czysta_oferta(tytul):
                    pobrane_id_s24.add(ogloszenie_id)
                    link = href if href.startswith("http") else f"https://sanok24.pl/{href.lstrip('/')}"
                    czysty_link = wyczysc_link(link)
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Sanok / okolice",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Sanok24",
                        "link": czysty_link
                    })
                    print(f"SANOK24 POBRANO: {tytul} -> {czysty_link}", flush=True)
    except Exception as e:
        debug["sanok24_err"] = str(e)[:100]


    # 6. Rzeszowiak.pl
    try:
        sesja_rz = cffi_requests.Session(impersonate="chrome")
        sesja_rz.get("https://www.rzeszowiak.pl/", timeout=15)
        url_zatrudnie = "https://www.rzeszowiak.pl/Praca-Zatrudnie-3040011151"
        r = sesja_rz.get(
            url_zatrudnie,
            headers={"Referer": "https://www.rzeszowiak.pl/"},
            timeout=15
        )
        debug["rzeszowiak"] = r.status_code
        if r.status_code == 200:
            r.encoding = "iso-8859-2"
            if "szukany tekst :" in r.text:
                tresc_listy = r.text.split("szukany tekst :", 1)[1]
            else:
                tresc_listy = r.text
            tresc_listy = tresc_listy.split("Strona 1 z", 1)[0]
            soup_lista = BeautifulSoup(tresc_listy, "html.parser")

            dodane_linki = set()
            for a in soup_lista.find_all("a", href=True):
                href = a.get("href", "").strip()
                tekst_linku = a.get_text(" ", strip=True)

                if (
                    not tekst_linku
                    or tekst_linku.endswith("...")
                    or "czytaj" in tekst_linku.lower()
                    or "rozwiń" in tekst_linku.lower()
                ):
                    continue

                if re.search(r"-\d{7,9}(?:\.html)?$", href.lower()) and "praca-zatrudnie" not in href.lower():
                    link = href if href.startswith("http") else f"https://www.rzeszowiak.pl/{href.lstrip('/')}"
                    czysty_link = wyczysc_link(link)

                    if czysty_link in dodane_linki:
                        continue

                    tytul = re.sub(r"^\d+\.\s*", "", tekst_linku).strip()

                    if len(tytul) > 5 and not any(z in tytul.lower() for z in ZAKAZANE):
                        dodane_linki.add(czysty_link)
                        oferty.append({
                            "tytul": tytul[:120],
                            "firma": "",
                            "lokalizacja": "Rzeszów / Podkarpacie",
                            "wynagrodzenie": "Sprawdź w ofercie",
                            "zrodlo": "Rzeszowiak",
                            "link": czysty_link
                        })
                        print(f"RZESZOWIAK POBRANO: {tytul} -> {czysty_link}", flush=True)
    except Exception as e:
        debug["rzeszowiak_err"] = str(e)[:100]

    # 7. Aplikuj.pl (Sanok +15 km - strony 1-3, tylko lokalne oferty bez promowanych z całej Polski)
    try:
        base_aplikuj = "https://" + "www.aplikuj.pl"
        dodane_aplikuj = set()
        lokalne_slowa = ("sanok", "zagórz", "lesko", "brzozów", "krosno", "podkarpackie")
        wykluczone_lokalizacje = (
            "holandia", "niemcy", "francja", "dania", "belgia", "austria", "€", "euro",
            "warszawa", "kraków", "wrocław", "poznań", "gdańsk", "katowice", "łódź",
            "bielsko-biała", "wałbrzych", "nowy tomyśl", "olsztyn", "białystok", "piła",
            "lubin", "kłodzko", "swarzędz", "kalisz", "szczecin", "cała polska", "praca regionalna"
        )

        for strona in range(1, 4):
            if strona == 1:
                url_aplikuj = f"{base_aplikuj}/praca/sanok?distance=15"
            else:
                url_aplikuj = f"{base_aplikuj}/praca/sanok/strona-{strona}?distance=15"

            r = cffi_requests.get(url_aplikuj, impersonate="chrome", timeout=15)
            debug[f"aplikuj_p{strona}"] = r.status_code

            if r.status_code != 200:
                continue

            soup = BeautifulSoup(r.text, "html.parser")
            for h3 in soup.find_all("h3"):
                a = h3.find("a", href=True) or h3.find_parent("a", href=True)
                if not a:
                    kafelek_tmp = h3.find_parent(["li", "article", "div"])
                    a = kafelek_tmp.find("a", href=re.compile(r"/oferta/|/praca/")) if kafelek_tmp else None

                if not a:
                    continue

                href = a.get("href", "").strip()
                if "/oferta/" not in href and "/praca/" not in href:
                    continue

                tytul = re.sub(r"\s+", " ", h3.get_text(" ", strip=True)).strip()
                if len(tytul) < 5 or any(z in tytul.lower() for z in ZAKAZANE):
                    continue

                kafelek = h3.find_parent(["li", "article"]) or h3.find_parent("div")
                tekst_kafelka = kafelek.get_text(" | ", strip=True).lower() if kafelek else tytul.lower()

                # Odrzucamy oferty z dopiskiem "(Sanok - XXkm)" gdzie odległość > 25 km
                m_dist = re.search(r"sanok\s*-\s*(\d+)\s*km", tekst_kafelka)
                if m_dist and int(m_dist.group(1)) > 25:
                    continue

                if any(w in tekst_kafelka for w in wykluczone_lokalizacje):
                    continue
                if not any(lok in tekst_kafelka for lok in lokalne_slowa):
                    continue

                link = href if href.startswith("http") else f"{base_aplikuj}/{href.lstrip('/')}"
                czysty_link = wyczysc_link(link)

                if czysty_link in dodane_aplikuj:
                    continue
                dodane_aplikuj.add(czysty_link)

                oferty.append({
                    "tytul": tytul[:120],
                    "firma": "",
                    "lokalizacja": "Sanok / Podkarpackie",
                    "wynagrodzenie": "Sprawdź w ofercie",
                    "zrodlo": "Aplikuj.pl",
                    "link": czysty_link
                })
                print(f"APLIKUJ [str.{strona}] POBRANO: {tytul} -> {czysty_link}", flush=True)
    except Exception as e:
        debug["aplikuj_err"] = str(e)[:100]



        # 8. Brzozowskie.pl (Oferty pracy Sanok i Brzozów)
    miasta_brzozowskie = [
        {"nazwa": "Sanok", "id": "119"},
        {"nazwa": "Brzozów", "id": "103"}
    ]

    dodane_brz = set()  # Wspólny zbiór linków, aby uniknąć duplikatów

    for miasto in miasta_brzozowskie:
        try:
            strona = 1
            while True:
                url_brz = (
                    f"https://brzozowskie.pl/?post_type=hp_listing&s="
                    f"&_category=23&miejscowosc={miasto['id']}&paged={strona}"
                )
                r = cffi_requests.get(url_brz, impersonate="chrome", timeout=15)
                debug[f"brzozowskie_{miasto['nazwa']}_p{strona}"] = r.status_code
                
                if r.status_code != 200:
                    break

                soup = BeautifulSoup(r.text, "html.parser")
                znalezione_na_stronie = 0

                for a in soup.find_all("a", href=True):
                    href = a.get("href", "").strip()
                    if "/oferta/" not in href:
                        continue
                    
                    link = wyczysc_link(href if href.startswith("http") else f"https://brzozowskie.pl{href}")
                    if link in dodane_brz:
                        continue
                    
                    naglowek = a.find(["h2", "h3", "h4"])
                    tytul = naglowek.get_text(" ", strip=True) if naglowek else a.get_text(" ", strip=True)
                    
                    if len(tytul) < 5 or "oferty pracy" in tytul.lower():
                        continue
                    
                    dodane_brz.add(link)
                    znalezione_na_stronie += 1
                    
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": miasto["nazwa"],
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Brzozowskie.pl",
                        "link": link
                    })

                # Jeśli na bieżącej podstronie nie było żadnych nowych ofert, kończymy przeglądanie miasta
                if znalezione_na_stronie == 0:
                    break
                    
                strona += 1

        except Exception as e:
            debug[f"brzozowskie_{miasto['nazwa']}_err"] = str(e)[:100]

    # 9. GoWork.pl (Sanok)
        try:
            base_gowork = "https://gowork.pl"
            url_gowork = f"{base_gowork}/praca/sanok;l"
            
            # Używamy sesji, aby zapisać ciasteczka anty-botowe ze strony głównej
            s_gowork = cffi_requests.Session(impersonate="chrome")
            headers_gw = {
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                "Accept-Language": "pl-PL,pl;q=0.9,en-US;q=0.8,en;q=0.7",
                "Upgrade-Insecure-Requests": "1",
            }
            
            # 1. Krok: wejście na stronę główną (pobranie cookies)
            s_gowork.get(base_gowork, headers=headers_gw, timeout=15)
            
            # 2. Krok: wejście na oferty z ustawionym Refererem
            headers_gw["Referer"] = f"{base_gowork}/"
            r = s_gowork.get(url_gowork, headers=headers_gw, timeout=15)
            debug["gowork"] = r.status_code
    
            if r.status_code == 200:
                soup = BeautifulSoup(r.text, "html.parser")
                dodane_gowork = set()
    
                for h3 in soup.find_all("h3"):
                    tytul = re.sub(r"\s+", " ", h3.get_text(" ", strip=True)).strip()
                    
                    if not tytul or len(tytul) < 5 or "Znajdź pracę" in tytul or "Praca w sąsiednich" in tytul:
                        continue
    
                    a_tag = h3.find_parent("a", href=True) or h3.find("a", href=True)
                    if not a_tag and h3.parent:
                        a_tag = h3.parent.find("a", href=True)
    
                    if not a_tag:
                        continue
    
                    href = a_tag.get("href", "").strip()
                    link = href if href.startswith("http") else f"{base_gowork}/{href.lstrip('/')}"
                    czysty_link = wyczysc_link(link)
    
                    if czysty_link in dodane_gowork:
                        continue
    
                    wynagrodzenie = "Sprawdź w ofercie"
                    karta = h3.parent
                    if karta:
                        tekst_karty = karta.get_text(" | ", strip=True)
                        match_placa = re.search(r"(\d[\d\s,.]*-\s*\d[\d\s,.]*(?:zł|€)/(?:msc|h|dzień)|\d[\d\s,.]*(?:zł|€)/(?:msc|h|dzień))", tekst_karty)
                        if match_placa:
                            wynagrodzenie = match_placa.group(1).strip()
    
                    if czy_czysta_oferta(tytul):
                        dodane_gowork.add(czysty_link)
                        oferty.append({
                            "tytul": tytul[:120],
                            "firma": "",
                            "lokalizacja": "Sanok",
                            "wynagrodzenie": wynagrodzenie,
                            "zrodlo": "GoWork.pl",
                            "link": czysty_link
                        })
                        print(f"GOWORK POBRANO: {tytul} -> {czysty_link}", flush=True)
        except Exception as e:
            debug["gowork_err"] = str(e)[:100]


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

import threading

def uruchom_w_tle():
    wynik = pobierz_wszystko()
    print("=== RAPORT SCRAPOWANIA ===", flush=True)
    print(json.dumps(wynik, ensure_ascii=False), flush=True)

@app.route("/")
def home():
    return "Scraper dziala!"

@app.route("/scrape")
def run_scrape():
    watek = threading.Thread(target=uruchom_w_tle)
    watek.start()
    return "OK - uruchomiono w tle", 200
