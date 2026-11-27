import os
import re
import time
import urllib.request
import json
from playwright.sync_api import sync_playwright

SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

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
        except Exception:
            pass
    print(f"Zapisano nowych ofert: {nowe} (z {len(lista)} znalezionych)")

def main():
    oferty = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            locale="pl-PL"
        )
        page = context.new_page()

        # 1. OLX Podkarpackie
        try:
            page.goto("https://olx.pl", timeout=30000)
            page.wait_for_timeout(3000)
            for a in page.query_selector_all('a[href*="/oferta/"]'):
                href = a.get_attribute("href") or ""
                tytul = (a.inner_text() or "").split("\n")[0].strip()
                if czy_czysta_oferta(tytul):
                    link = href if href.startswith("http") else f"https://olx.pl{href}"
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Podkarpackie",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "OLX",
                        "link": link.split("?")[0]
                    })
        except Exception as e:
            print("OLX błąd:", e)

        # 2. Pracuj.pl Sanok +20km
        try:
            page.goto("https://pracuj.pl", timeout=30000)
            page.wait_for_timeout(3000)
            for a in page.query_selector_all('a[href*=",oferta,"]'):
                href = a.get_attribute("href") or ""
                tytul = (a.inner_text() or "").split("\n")[0].strip()
                if len(tytul) > 5:
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "",
                        "lokalizacja": "Sanok (+20 km)",
                        "wynagrodzenie": "Sprawdź w ofercie",
                        "zrodlo": "Pracuj.pl",
                        "link": href.split("?")[0]
                    })
        except Exception as e:
            print("Pracuj.pl błąd:", e)

        # 3. Praca.pl Podkarpackie
        try:
            page.goto("https://praca.pl", timeout=30000)
            page.wait_for_timeout(3000)
            for a in page.query_selector_all('a[href*="_"]'):
                href = a.get_attribute("href") or ""
                tytul = (a.inner_text() or "").split("\n")[0].strip()
                if re.search(r"_\d+\.html$", href) and len(tytul) > 5:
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
            print("Praca.pl błąd:", e)

        # 4. PUP Sanok (Centralna Baza Ofert Pracy - Sanok)
        try:
            page.goto("https://praca.gov.pl", timeout=30000)
            page.wait_for_timeout(5000)
            for a in page.query_selector_all('a[href*="szczegolyOferty"]'):
                href = a.get_attribute("href") or ""
                tytul = (a.inner_text() or "").split("\n")[0].strip()
                if len(tytul) > 4:
                    link = href if href.startswith("http") else f"https://praca.gov.pl{href}"
                    oferty.append({
                        "tytul": tytul[:120],
                        "firma": "Urząd Pracy",
                        "lokalizacja": "Sanok (+30 km)",
                        "wynagrodzenie": "Wg oferty PUP",
                        "zrodlo": "PUP Sanok",
                        "link": link
                    })
        except Exception as e:
            print("PUP Sanok błąd:", e)

        # 5. Krosno24.pl (Anonse -> Praca)
        try:
            page.goto("https://krosno24.pl", timeout=30000)
            page.wait_for_timeout(3000)
            kat = page.query_selector('a[href*="praca"]')
            if kat:
                kat_href = kat.get_attribute("href") or ""
                kat_url = kat_href if kat_href.startswith("http") else f"https://krosno24.pl{kat_href}"
                page.goto(kat_url, timeout=30000)
                page.wait_for_timeout(3000)
                for a in page.query_selector_all('a[href*="anonse/"]'):
                    href = a.get_attribute("href") or ""
                    tytul = (a.inner_text() or "").split("\n")[0].strip()
                    if re.search(r"\d{4,}", href) and czy_czysta_oferta(tytul):
                        link = href if href.startswith("http") else f"https://krosno24.pl{href}"
                        oferty.append({
                            "tytul": tytul[:120],
                            "firma": "",
                            "lokalizacja": "Krosno / okolice",
                            "wynagrodzenie": "Sprawdź w ofercie",
                            "zrodlo": "Krosno24.pl",
                            "link": link.split("?")[0]
                        })
        except Exception as e:
            print("Krosno24 błąd:", e)

        # 6. Indeed oraz Jooble (Sanok)
        for nazwa, url in [
            ("Indeed", "https://indeed.com"),
            ("Jooble", "https://jooble.org")
        ]:
            try:
                page.goto(url, timeout=30000)
                page.wait_for_timeout(3000)
                for a in page.query_selector_all("a[href]"):
                    href = a.get_attribute("href") or ""
                    tytul = (a.inner_text() or "").split("\n")[0].strip()
                    if len(tytul) > 8 and czy_czysta_oferta(tytul) and ("clk" in href or "desc" in href or "jdp" in href):
                        oferty.append({
                            "tytul": tytul[:120],
                            "firma": "",
                            "lokalizacja": "Sanok / okolice",
                            "wynagrodzenie": "Sprawdź w ofercie",
                            "zrodlo": nazwa,
                            "link": href if href.startswith("http") else f"https://{nazwa.lower()}.com{href}"
                        })
            except Exception as e:
                print(f"{nazwa} błąd:", e)

        browser.close()

    unikalne = list({o["link"]: o for o in oferty}.values())
    zapisz_oferty(unikalne)

if __name__ == "__main__":
    main()
