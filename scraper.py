import os
import re
from playwright.sync_api import sync_playwright
from supabase import create_client

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

def zapisz_oferty(lista_ofert):
    nowe = 0
    for oferta in lista_ofert:
        if not oferta.get("tytul") or not oferta.get("link"):
            continue
        try:
            res = supabase.table("oferty").upsert(
                oferta, on_conflict="link", ignore_duplicates=True
            ).execute()
            if res.data:
                nowe += 1
        except Exception as e:
            print(f"Błąd zapisu {oferta.get('link')}: {e}")
    print(f"Zapisano {nowe} nowych ofert.")

def pobierz_wszystko():
    wszystkie = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        # 1. OLX Podkarpackie
        try:
            print("Skanuję OLX...")
            page.goto("https://olx.pl", timeout=45000)
            page.wait_for_timeout(3000)
            karty = page.locator('[data-cy="l-card"]').all()
            for k in karty[:25]:
                try:
                    tytul = k.locator('h4').inner_text().strip()
                    href = k.locator('a').first.get_attribute('href')
                    link = href if href.startswith('http') else f"https://olx.pl{href}"
                    tekst = k.inner_text()
                    cena_match = re.search(r'(\d[\d\s,.]*zł[^\n]*)', tekst)
                    cena = cena_match.group(1).strip() if cena_match else "Brak widełek"
                    wszystkie.append({
                        "tytul": tytul, "firma": "", "lokalizacja": "Podkarpackie",
                        "wynagrodzenie": cena, "zrodlo": "OLX", "link": link.split('#')[0]
                    })
                except: pass
        except Exception as e: print("Błąd OLX:", e)

        # 2. Pracuj.pl Sanok +20km
        try:
            print("Skanuję Pracuj.pl...")
            page.goto("https://pracuj.pl", timeout=45000)
            page.wait_for_timeout(3000)
            oferty = page.locator('[data-test="default-offer"]').all()
            for o in oferty[:25]:
                try:
                    tytul = o.locator('[data-test="offer-title"]').inner_text().strip()
                    link = o.locator('[data-test="link-offer"]').first.get_attribute('href')
                    firma = o.locator('[data-test="text-company-name"]').inner_text().strip()
                    lok = o.locator('[data-test="text-region"]').inner_text().strip()
                    try: cena = o.locator('[data-test="offer-salary"]').inner_text().strip()
                    except: cena = "Brak widełek"
                    wszystkie.append({
                        "tytul": tytul, "firma": firma, "lokalizacja": lok,
                        "wynagrodzenie": cena, "zrodlo": "Pracuj.pl", "link": link.split('?')[0]
                    })
                except: pass
        except Exception as e: print("Błąd Pracuj.pl:", e)

        # 3 & 4. eSanok.pl oraz Sanok24.pl
        for nazwa, url in [("eSanok.pl", "https://esanok.pl"), ("Sanok24.pl", "https://sanok24.pl")]:
            try:
                print(f"Skanuję {nazwa}...")
                page.goto(url, timeout=45000)
                page.wait_for_timeout(2000)
                linki = page.locator('a[href*="/ogloszenie/"], a[href*="/ogloszenia/"]').all()
                for a in linki:
                    try:
                        href = a.get_attribute('href')
                        tytul = a.inner_text().strip()
                        if len(tytul) > 5 and href and ("ogloszenie" in href or re.search(r'/\d+', href)):
                            full_link = href if href.startswith('http') else f"https://{nazwa.lower()}{href}"
                            wszystkie.append({
                                "tytul": tytul.split('\n')[0], "firma": "", "lokalizacja": "Sanok i okolice",
                                "wynagrodzenie": "Sprawdź w ofercie", "zrodlo": nazwa, "link": full_link
                            })
                    except: pass
            except Exception as e: print(f"Błąd {nazwa}:", e)

        # 5. Praca.pl Podkarpackie
        try:
            print("Skanuję Praca.pl...")
            page.goto("https://praca.pl", timeout=45000)
            page.wait_for_timeout(3000)
            oferty = page.locator('.listing__item').all()
            for o in oferty[:25]:
                try:
                    a = o.locator('a.listing__title').first
                    tytul = a.inner_text().strip()
                    href = a.get_attribute('href')
                    link = href if href.startswith('http') else f"https://praca.pl{href}"
                    wszystkie.append({
                        "tytul": tytul, "firma": "", "lokalizacja": "Podkarpackie",
                        "wynagrodzenie": "Sprawdź w ofercie", "zrodlo": "Praca.pl", "link": link
                    })
                except: pass
        except Exception as e: print("Błąd Praca.pl:", e)

        # 6. Jobsora Podkarpackie
        try:
            print("Skanuję Jobsora...")
            page.goto("https://jobsora.com", timeout=45000)
            page.wait_for_timeout(3000)
            oferty = page.locator('article').all()
            for o in oferty[:20]:
                try:
                    a = o.locator('h2 a').first
                    tytul = a.inner_text().strip()
                    link = a.get_attribute('href')
                    wszystkie.append({
                        "tytul": tytul, "firma": "", "lokalizacja": "Podkarpackie",
                        "wynagrodzenie": "Sprawdź w ofercie", "zrodlo": "Jobsora", "link": link
                    })
                except: pass
        except Exception as e: print("Błąd Jobsora:", e)

        # 7 & 8. Indeed i Jooble
        for nazwa, url in [
            ("Indeed", "https://indeed.com"),
            ("Jooble", "https://jooble.org")
        ]:
            try:
                print(f"Skanuję {nazwa}...")
                page.goto(url, timeout=30000)
                page.wait_for_timeout(3000)
                for a in page.locator('a').all()[:60]:
                    href = a.get_attribute('href') or ""
                    txt = a.inner_text().strip()
                    if len(txt) > 10 and ("/rc/clk" in href or "viewjob" in href or "/desc/" in href):
                        full = href if href.startswith('http') else (f"https://indeed.com{href}" if nazwa=="Indeed" else f"https://jooble.org{href}")
                        wszystkie.append({
                            "tytul": txt.split('\n')[0], "firma": "", "lokalizacja": "Sanok / Podkarpackie",
                            "wynagrodzenie": "Sprawdź w ofercie", "zrodlo": nazwa, "link": full
                        })
            except Exception as e: print(f"Blokada lub błąd {nazwa}:", e)

        browser.close()
    print(f"Łącznie znaleziono kandydatów: {len(wszystkie)}")
    zapisz_oferty(wszystkie)

if __name__ == "__main__":
    pobierz_wszystko()
