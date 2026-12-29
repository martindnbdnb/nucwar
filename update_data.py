import os
import json
import time
import feedparser
from datetime import datetime, timezone
from google import genai
from google.genai import types

RSS_FEEDS = [
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://feeds.bbci.co.uk/news/world/latin_america/rss.xml",
    "https://www.iaea.org/feeds/topnews",
    "https://news.google.com/rss/search?q=nuclear+OR+DEFCON+OR+ICBM+OR+NATO+Russia&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=Cuba+US+military+OR+Russia+OR+UN&hl=en-US&gl=US&ceid=US:en"
]

def fetch_headlines(max_per_feed=8):
    headlines = []
    for url in RSS_FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:max_per_feed]:
                title = entry.get("title", "").strip()
                if title:
                    headlines.append(f"- {title}")
        except Exception as e:
            print(f"Chyba při načítání {url}: {e}")
    return "\n".join(headlines)

def generate_assessment(headlines):
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    prompt = f"""
Jsi globální bezpečnostní analytik pro dashboard nucwar.cz.
Na základě níže uvedených aktuálních titulků z RSS a veřejných OSINT indikátorů (včetně Hodin soudného dne) vypracuj věcné, faktické vyhodnocení rizika jaderného konfliktu v češtině.

Vždy zahrň do pole "hotspots" minimálně tato ohniska:
1. Východní Evropa (Ukrajina / Rusko / NATO)
2. Blízký východ (Írán / Izrael / USA)
3. Indo-Pacifik (Tchaj-wan / KLDR / Čína)
4. Kuba a Karibik (vojenská eskalace USA–Kuba, diplomatické reakce Ruska, Číny a Rady bezpečnosti OSN)

Aktuální titulky:
{headlines}

Vrať VÝHRADNĚ validní JSON v přesně této struktuře (bez markdown obalu):
{{
  "updated_at": "ISO-8601 UTC timestamp",
  "risk_index": 0-100 (celé číslo),
  "defcon": 1-5 (celé číslo, 5 = klid, 1 = maximální pohotovost),
  "doomsday_clock": "např. 89 sekund do půlnoci",
  "summary": "Stručné shrnutí globální situace (2-3 věty).",
  "hotspots": [
    {{
      "id": "kuba",
      "name": "Kuba a Karibik",
      "level": "KRITICKÉ" | "VYSOKÉ" | "ZVÝŠENÉ" | "NÍZKÉ",
      "score": 0-100,
      "status": "Krátký popis aktuálního dění (1-2 věty)."
    }}
  ],
  "key_events": [
    "Krátký bod z aktuálního dění (max 5 bodů)"
  ]
}}
"""

    for attempt in range(1, 5):
        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            break
        except Exception as e:
            err = str(e)
            if "503" in err or "UNAVAILABLE" in err or "429" in err:
                if attempt == 4:
                    raise
                print(f"API je přetížené (pokus {attempt}/4), zkouším znovu za 20 sekund...")
                time.sleep(20)
            else:
                raise

    data = json.loads(response.text)
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return data

def main():
    headlines = fetch_headlines()
    data = generate_assessment(headlines)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("data.json úspěšně vygenerován.")

if __name__ == "__main__":
    main()
