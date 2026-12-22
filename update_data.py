import os
import json
import time
from datetime import datetime, timezone
import feedparser
from google import genai
from google.genai import types

# RSS zdroje pro monitoring globální bezpečnosti
RSS_FEEDS = [
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://www.reutersagency.com/feed/?best-topics=political-general&post_type=best",
    "https://www.iaea.org/feeds/topnews"
]

def fetch_latest_headlines(limit_per_feed=10):
    headlines = []
    for url in RSS_FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:limit_per_feed]:
                title = entry.get("title", "").strip()
                published = entry.get("published", "")
                if title:
                    headlines.append(f"- {title} ({published})")
        except Exception as e:
            print(f"Chyba při stahování RSS {url}: {e}")
    return "\n".join(headlines)

def generate_risk_assessment(headlines_text):
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    prompt = f"""
Jsi analytik globální bezpečnosti pro datový dashboard nucwar.cz.
Na základě následujících aktuálních zpráv z RSS a tvých znalostí o stavu jaderného rizika (Bulletin of the Atomic Scientists - Doomsday Clock, veřejné odhady DEFCON) vygeneruj přesný JSON objekt.

Aktuální zprávy:
{headlines_text}

Požadovaná struktura JSON (vrať POUZE validní JSON bez markdownu a bez komentářů):
{{
  "last_updated": "{now_iso}",
  "doomsday_clock": {{
    "seconds_to_midnight": 89,
    "year": 2026,
    "source": "Bulletin of the Atomic Scientists"
  }},
  "defcon": {{
    "estimated_level": 3,
    "description": "Zvýšená pohotovost na základě veřejných OSINT indikátorů"
  }},
  "global_escalation_index": 64,
  "risk_horizon_days": 1420,
  "hotspots": [
    {{
      "id": "eastern_europe",
      "name": "Východní Evropa / Ukrajina",
      "score": 78,
      "trend": "stable",
      "summary": "Stručné, věcné shrnutí aktuální situace v češtině (max 2 věty)."
    }},
    {{
      "id": "middle_east",
      "name": "Blízký východ / Írán",
      "score": 71,
      "trend": "up",
      "summary": "..."
    }},
    {{
      "id": "korean_peninsula",
      "name": "Korejský poloostrov",
      "score": 62,
      "trend": "stable",
      "summary": "..."
    }},
    {{
      "id": "taiwan_strait",
      "name": "Tchaj-wanský průliv",
      "score": 55,
      "trend": "up",
      "summary": "..."
    }},
    {{
      "id": "india_pakistan",
      "name": "Indie a Pákistán",
      "score": 41,
      "trend": "down",
      "summary": "..."
    }}
  ],
  "timeline": [
    {{
      "date": "2026-12-22",
      "region": "Globální",
      "impact": "medium",
      "title": "Krátký věcný titulek v češtině",
      "description": "Jedna věta bez senzacechtivosti."
    }}
  ]
}}

Pravidla:
- Hodnoty `trend` mohou být pouze "up", "down" nebo "stable".
- Hodnoty `impact` mohou být pouze "low", "medium" nebo "high".
- Piš vše česky, věcně a fakticky.
- Do `timeline` vyber 4 nejrelevantnější události ze zpráv.
"""

    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2
                )
            )
            return json.loads(response.text)
        except Exception as e:
            if "503" in str(e) and attempt < 2:
                print(f"Model je přetížený (503), zkouším znovu za 15 sekund... (pokus {attempt + 1}/3)")
                time.sleep(15)
            else:
                raise

if __name__ == "__main__":
    print("Stahuji RSS kanály...")
    headlines = fetch_latest_headlines()
    print("Spouštím analýzu přes Gemini API...")
    data = generate_risk_assessment(headlines)

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print("Hotovo! Soubor data.json byl úspěšně vygenerován.")
