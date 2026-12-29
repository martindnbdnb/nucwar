import os
import json
import re
import math
import time
import feedparser
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from google import genai
from google.genai import types

RSS_FEEDS = [
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://feeds.bbci.co.uk/news/world/latin_america/rss.xml",
    "https://www.iaea.org/feeds/topnews",
    "https://news.google.com/rss/search?q=nuclear+OR+DEFCON+OR+ICBM+OR+NATO+Russia&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=Cuba+US+military+OR+Russia+OR+UN&hl=en-US&gl=US&ceid=US:en",
    "https://news.google.com/rss/search?q=North+Korea+missile+OR+Taiwan+China+military+OR+Iran+nuclear&hl=en-US&gl=US&ceid=US:en"
]

def fetch_headlines(max_per_feed=8):
    headlines = []
    for url in RSS_FEEDS:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:max_per_feed]:
                title = entry.get("title", "").strip()
                published = entry.get("published", "").strip()
                if title:
                    suffix = f" ({published})" if published else ""
                    headlines.append(f"- {title}{suffix}")
        except Exception as e:
            print(f"Chyba při načítání {url}: {e}")
    return "\n".join(headlines)

def parse_json_safe(text):
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)

def format_prague_now():
    try:
        tz = ZoneInfo("Europe/Prague")
        now_local = datetime.now(tz)
        zone_label = now_local.strftime("%Z") or "CET"
        return now_local.strftime(f"%Y-%m-%d %H:%M {zone_label}")
    except Exception:
        now_local = datetime.now(timezone(timedelta(hours=1)))
        return now_local.strftime("%Y-%m-%d %H:%M CET")

def generate_assessment(headlines):
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    prompt = f"""
Jsi globální bezpečnostní analytik pro OSINT dashboard nucwar.cz.
Na základě níže uvedených aktuálních titulků z RSS a veřejných OSINT indikátorů (včetně Hodin soudného dne) vypracuj věcné, faktické vyhodnocení rizika jaderného konfliktu v češtině.

Vždy zahrň do pole "hotspots" přesně těchto 6 ohnisek (zachovej přesně anglické hodnoty trend: "up", "stable", nebo "down"):
1. region: "Kuba a Karibik", parties: "USA / Kuba / Rusko / OSN"
2. region: "Východní Evropa", parties: "Ukrajina / NATO / Rusko"
3. region: "Blízký východ", parties: "Írán / Izrael"
4. region: "Korejský poloostrov", parties: "KLDR / Jižní Korea / USA"
5. region: "Tchaj-wanský průliv", parties: "Čína / USA"
6. region: "Jižní Asie", parties: "Indie / Pákistán"

Aktuální titulky:
{headlines}

Vrať VÝHRADNĚ validní JSON v přesně této struktuře (bez markdown obalu):
{{
  "doomsdayClock": {{
    "secondsToMidnight": 89,
    "changeText": "např. -1 s oproti předchozímu roku",
    "maxSeconds": 180
  }},
  "defcon": {{
    "level": 3,
    "label": "např. Zvýšená pohotovost nebo Kritická pohotovost"
  }},
  "globalIndex": {{
    "score": 64,
    "trend7d": "+2 %"
  }},
  "hotspots": [
    {{
      "region": "Kuba a Karibik",
      "parties": "USA / Kuba / Rusko / OSN",
      "score": 82,
      "trend": "up",
      "summary": "Krátký věcný popis aktuálního dění (1-2 věty)."
    }}
  ],
  "timeline": [
    {{
      "date": "YYYY-MM-DD",
      "source": "Reuters",
      "category": "Vojenská akce",
      "impact": 3,
      "text": "Stručný popis zachycené události (1-2 věty)."
    }}
  ]
}}

Pravidla:
- "score" v hotspots i globalIndex je celé číslo 0-100.
- "defcon.level" je celé číslo 1-5 (1 = nejvyšší pohotovost, 5 = běžný stav).
- "doomsdayClock.secondsToMidnight" nastav podle nejaktuálnějších údajů Bulletin of the Atomic Scientists.
- "trend" smí být výhradně "up", "stable" nebo "down".
- "timeline" obsahuje 4 až 6 nejvýznamnějších událostí seřazených od nejnovější (záporné "impact" snižuje riziko, kladné zvyšuje).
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

    data = parse_json_safe(response.text)

    # Pevně řízená pole pro naprostou kompatibilitu s index.html
    data["siteConfig"] = {
        "authorName": "Martin Mazur",
        "contactEmail": "mail@martinmazur.cz"
    }
    data["lastUpdated"] = format_prague_now()

    if isinstance(data.get("doomsdayClock"), dict):
        data["doomsdayClock"].setdefault("maxSeconds", 180)

    score = max(0, min(100, int(data.get("globalIndex", {}).get("score", 64))))
    horizon_years = max(0.15, min(15.0, 3.42 * math.exp(-0.04 * (score - 64))))
    target_dt = datetime.now(timezone.utc) + timedelta(days=horizon_years * 365.25)
    data["riskHorizon"] = {
        "targetIsoDate": target_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    }

    if isinstance(data.get("hotspots"), list):
        data["hotspots"].sort(key=lambda x: x.get("score", 0), reverse=True)

    if isinstance(data.get("timeline"), list):
        data["timeline"].sort(key=lambda x: x.get("date", ""), reverse=True)

    return data

def main():
    headlines = fetch_headlines()
    data = generate_assessment(headlines)
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("data.json úspěšně vygenerován.")

if __name__ == "__main__":
    main()
