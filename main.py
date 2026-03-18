import requests
from bs4 import BeautifulSoup
import json
import time
import os
from datetime import datetime

# ==============================
# KONFIGURACJA
# ==============================
DISCORD_WEBHOOK = os.environ.get('DISCORD_WEBHOOK', '')
MAX_PRICE = 600
CHECK_INTERVAL = 600  # 10 minut
SEEN_FILE = "iphone_seen_ids.json"

DAMAGE_KEYWORDS = [
    "bateria", "battery", "baterię", "baterie",
    "wyświetlacz", "ekran", "display", "lcd",
    "uszkodzony", "uszkodzona", "uszkodzenie",
    "pęknięty", "pęknięta", "pęknięcie",
    "do naprawy", "niedziałający",
    "icloud", "locked", "zablokowany",
    "parts", "części", "na części"
]

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36"

def send_discord_notification(item):
    """Wysyła powiadomienie na Discord"""
    if not DISCORD_WEBHOOK:
        print("⚠️ Brak webhooka Discord!")
        return False
    
    # Kolor w zależności od ceny
    if item['price_value'] < 300:
        color = 3066993  # zielony
    elif item['price_value'] < 500:
        color = 15844367  # złoty
    else:
        color = 15158332  # czerwony
    
    embed = {
        "title": "🔥 NOWY iPHONE DO NAPRAWY!",
        "description": f"**{item['title']}**",
        "color": color,
        "fields": [
            {"name": "💰 Cena", "value": item['price'], "inline": True},
            {"name": "📍 Lokalizacja", "value": item['location'], "inline": True},
            {"name": "🔍 Typ uszkodzenia", "value": item['damage_type'] if item['damage_type'] else "Sprawdź ogłoszenie", "inline": False},
            {"name": "🔗 Link", "value": f"[>>> KLIKNIJ TUTAJ <<<]({item['link']})", "inline": False}
        ],
        "footer": {"text": f"OLX Monitor • {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}"},
        "thumbnail": {"url": "https://upload.wikimedia.org/wikipedia/commons/thumb/f/fa/Apple_logo_black.svg/505px-Apple_logo_black.svg.png"}
    }
    
    data = {"embeds": [embed], "username": "iPhone Monitor"}
    
    try:
        response = requests.post(DISCORD_WEBHOOK, json=data, timeout=10)
        if response.status_code == 204:
            print(f"✅ [{datetime.now().strftime('%H:%M:%S')}] Wysłano na Discord!")
            return True
        else:
            print(f"⚠️ Błąd Discord: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Błąd wysyłania: {e}")
        return False

def load_seen_ids():
    """Wczytuje listę widzianych ogłoszeń"""
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except:
            return set()
    return set()

def save_seen_ids(seen_ids):
    """Zapisuje listę widzianych ogłoszeń"""
    try:
        with open(SEEN_FILE, "w", encoding="utf-8") as f:
            json.dump(list(seen_ids), f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"⚠️ Błąd zapisu: {e}")

def extract_price_value(price_text):
    """Wyciąga liczbę z tekstu ceny"""
    try:
        numbers = ''.join(filter(str.isdigit, price_text))
        return int(numbers) if numbers else 999999
    except:
        return 999999

def detect_damage_type(title, description=""):
    """Wykrywa typ uszkodzenia"""
    text = (title + " " + description).lower()
    found_damages = []
    
    if any(word in text for word in ["bateria", "battery", "baterię"]):
        found_damages.append("🔋 Bateria")
    if any(word in text for word in ["wyświetlacz", "ekran", "display", "lcd"]):
        found_damages.append("📱 Wyświetlacz")
    if any(word in text for word in ["icloud", "locked", "zablokowany"]):
        found_damages.append("🔒 iCloud")
    if any(word in text for word in ["pęknięty", "pęknięta", "stłuczony"]):
        found_damages.append("💥 Pęknięcie")
    if any(word in text for word in ["parts", "części", "na części"]):
        found_damages.append("🔧 Na części")
    
    return ", ".join(found_damages) if found_damages else None

def is_damaged_iphone(title, description=""):
    """Sprawdza czy to uszkodzony iPhone"""
    text = (title + " " + description).lower()
    if "iphone" not in text:
        return False
    return any(keyword in text for keyword in DAMAGE_KEYWORDS)

def get_current_listings():
    """Pobiera ogłoszenia z OLX"""
    search_url = f"https://www.olx.pl/elektronika/telefony/q-iphone/?search%5Border%5D=created_at%3Adesc&search%5Bfilter_float_price%3Ato%5D={MAX_PRICE}"
    headers = {"User-Agent": USER_AGENT}
    
    try:
        r = requests.get(search_url, headers=headers, timeout=15)
        r.raise_for_status()
    except Exception as e:
        print(f"❌ [{datetime.now().strftime('%H:%M:%S')}] Błąd połączenia: {e}")
        return []

    soup = BeautifulSoup(r.text, "html.parser")
    listings = []

    for card in soup.find_all("div", {"data-cy": "l-card"}):
        try:
            a_tag = card.find("a")
            if not a_tag or not a_tag.get("href"):
                continue

            link = a_tag["href"]
            if not link.startswith("http"):
                link = "https://www.olx.pl" + link
            
            ad_id = link.split("-ID")[1].split(".")[0] if "-ID" in link else None
            if not ad_id:
                continue

            title = card.find("h6").get_text(strip=True) if card.find("h6") else "Brak tytułu"
            
            if not is_damaged_iphone(title):
                continue
            
            price_tag = card.find("p", {"data-testid": "ad-price"})
            price_text = price_tag.get_text(strip=True) if price_tag else "Brak ceny"
            price_value = extract_price_value(price_text)
            
            if price_value > MAX_PRICE:
                continue
            
            loc_tag = card.find("p", {"data-testid": "location-date"})
            location_date = loc_tag.get_text(strip=True) if loc_tag else ""
            location = location_date.split("-")[-1].strip() if "-" in location_date else location_date
            
            damage_type = detect_damage_type(title)

            listings.append({
                "id": ad_id,
                "title": title,
                "price": price_text,
                "price_value": price_value,
                "location": location,
                "link": link,
                "damage_type": damage_type
            })
            
        except:
            continue

    return listings

def main():
    """Główna funkcja programu"""
    print("=" * 80)
    print("📱 MONITOR iPHONE'ÓW - OLX.PL (Render.com Edition)")
    print(f"💰 Maksymalna cena: {MAX_PRICE} zł")
    print(f"⏱️  Sprawdzanie co: {CHECK_INTERVAL // 60} minut")
    print(f"📅 Start: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    
    if not DISCORD_WEBHOOK:
        print("❌ BŁĄD: Brak DISCORD_WEBHOOK w zmiennych środowiskowych!")
        print("❌ Ustaw zmienną w panelu Render.com!")
        time.sleep(60)
        return
    
    print("✅ Webhook Discord skonfigurowany!")
    print("🔄 Monitorowanie uruchomione...\n")
    
    seen_ids = load_seen_ids()
    check_count = 0
    
    while True:
        try:
            check_count += 1
            print(f"\n{'─' * 80}")
            print(f"🔍 Sprawdzanie #{check_count} - {datetime.now().strftime('%H:%M:%S')}")
            
            current_listings = get_current_listings()
            current_ids = {item["id"] for item in current_listings}
            new_listings = [item for item in current_listings if item["id"] not in seen_ids]

            if new_listings:
                print(f"🔥 ZNALEZIONO {len(new_listings)} NOWYCH OGŁOSZEŃ!")
                print("─" * 80)
                
                for item in new_listings:
                    print(f"\n📱 {item['title']}")
                    print(f"💰 {item['price']} | 📍 {item['location']}")
                    if item['damage_type']:
                        print(f"🔍 {item['damage_type']}")
                    print(f"🔗 {item['link']}")
                    
                    send_discord_notification(item)
                    time.sleep(2)
                
                seen_ids.update(current_ids)
                save_seen_ids(seen_ids)
                print(f"\n✅ Zaktualizowano bazę ogłoszeń")
                
            else:
                print(f"⏳ Brak nowych ogłoszeń (sprawdzonych: {len(current_listings)})")

        except KeyboardInterrupt:
            print("\n\n✋ Zatrzymano przez użytkownika")
            break
        except Exception as e:
            print(f"❌ Nieoczekiwany błąd: {e}")
            print("⏳ Ponawianie za 60 sekund...")
            time.sleep(60)
            continue

        print(f"💤 Następne sprawdzenie za {CHECK_INTERVAL // 60} minut...")
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
