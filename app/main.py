from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from typing import Optional
import httpx
import sqlite3
from datetime import datetime
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import os
from contextlib import contextmanager, asynccontextmanager  


DB_PATH = "countries.db"
CACHE_DIR = Path("cache")
CACHE_DIR.mkdir(exist_ok=True)

@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS countries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                capital TEXT,
                region TEXT,
                population INTEGER NOT NULL,
                currency_code TEXT,
                exchange_rate REAL,
                estimated_gdp REAL,
                flag_url TEXT,
                last_refreshed_at TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS refresh_status (
                id INTEGER PRIMARY KEY DEFAULT 1,
                last_refreshed_at TEXT,
                total_countries INTEGER DEFAULT 0,
                CHECK (id = 1)
            )
        """)
        cursor.execute("""
            INSERT OR IGNORE INTO refresh_status (id, total_countries) 
            VALUES (1, 0)
        """)
        conn.commit()
        print("✅ Database initialized successfully")


@asynccontextmanager
async def lifespan(app: FastAPI):
   
    init_db()
    print("🚀 App started successfully!")
    yield
    
    print("🛑 App shutting down...")


app = FastAPI(title="Country Currency & Exchange API", lifespan=lifespan)


def generate_summary_image(total_countries: int, top_countries: list, timestamp: str):
    width, height = 800, 600
    img = Image.new('RGB', (width, height), color='#1a1a2e')
    draw = ImageDraw.Draw(img)

    try:
        title_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)
        subtitle_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
        text_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
        small_font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14)
    except:
        title_font = ImageFont.load_default()
        subtitle_font = ImageFont.load_default()
        text_font = ImageFont.load_default()
        small_font = ImageFont.load_default()

    title = "Country Summary Report"
    draw.text((width//2, 70), title, fill='white', font=title_font, anchor='mm')
    subtitle = f"Total Countries: {total_countries}"
    draw.text((width//2, 110), subtitle, fill='#aaaaaa', font=subtitle_font, anchor='mm')
    draw.text((40, 160), "Top 5 Countries by GDP", fill='white', font=text_font)

    y_pos = 200
    for idx, country in enumerate(top_countries, 1):
        gdp = country['estimated_gdp']
        gdp_text = f"${gdp/1e9:.2f}B" if gdp else "N/A"
        name_text = f"{idx}. {country['name']}"
        draw.text((40, y_pos), name_text, fill='white', font=text_font)
        details = f"GDP: {gdp_text} | Population: {country['population']:,}"
        draw.text((60, y_pos + 25), details, fill='#aaaaaa', font=small_font)
        y_pos += 60

    footer = f"Last Updated: {datetime.fromisoformat(timestamp).strftime('%Y-%m-%d %H:%M:%S')}"
    draw.text((width//2, height - 30), footer, fill='#888888', font=small_font, anchor='mm')

    image_path = CACHE_DIR / "summary.png"
    img.save(image_path)


@app.post("/countries/refresh")
async def refresh_countries():
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
           
            try:
                countries_response = await client.get(
                    "https://restcountries.com/v2/all?fields=name,capital,region,population,flag,currencies"
                )
                countries_response.raise_for_status()
            except Exception as e:
                raise HTTPException(
                    status_code=503,
                    detail={
                        "error": "External data source unavailable",
                        "details": "Could not fetch data from REST Countries API"
                    }
                )
            
           
            try:
                rates_response = await client.get("https://open.er-api.com/v6/latest/USD")
                rates_response.raise_for_status()
            except Exception as e:
                raise HTTPException(
                    status_code=503,
                    detail={
                        "error": "External data source unavailable",
                        "details": "Could not fetch data from Exchange Rate API"
                    }
                )
        
        countries = countries_response.json()
        exchange_rates = rates_response.json()['rates']
        
        with get_db() as conn:
            cursor = conn.cursor()
            
            for country in countries:
                name = country.get('name')
                capital = country.get('capital')
                region = country.get('region')
                population = country.get('population', 0)
                flag_url = country.get('flag')
                
                currency_code = None
                exchange_rate = None
                estimated_gdp = 0
                
                
                currencies = country.get('currencies', [])
                if currencies and len(currencies) > 0:
                    currency_code = currencies[0].get('code')
                    
                    if currency_code and currency_code in exchange_rates:
                        exchange_rate = exchange_rates[currency_code]
                        random_multiplier = random.uniform(1000, 2000)
                        estimated_gdp = (population * random_multiplier) / exchange_rate
                    else:
                        estimated_gdp = None
                
                now = datetime.utcnow().isoformat()
                
                
                cursor.execute("""
                    INSERT INTO countries 
                    (name, capital, region, population, currency_code, exchange_rate, 
                     estimated_gdp, flag_url, last_refreshed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                    capital = excluded.capital,
                    region = excluded.region,
                    population = excluded.population,
                    currency_code = excluded.currency_code,
                    exchange_rate = excluded.exchange_rate,
                    estimated_gdp = excluded.estimated_gdp,
                    flag_url = excluded.flag_url,
                    last_refreshed_at = excluded.last_refreshed_at
                """, (name, capital, region, population, currency_code, exchange_rate,
                      estimated_gdp, flag_url, now))
            
            
            cursor.execute("SELECT COUNT(*) as total FROM countries")
            total_countries = cursor.fetchone()[0]
            
            cursor.execute("""
                UPDATE refresh_status 
                SET last_refreshed_at = ?, total_countries = ? 
                WHERE id = 1
            """, (now, total_countries))
            
            conn.commit()
            
            
            cursor.execute("""
                SELECT name, estimated_gdp, population 
                FROM countries 
                WHERE estimated_gdp IS NOT NULL
                ORDER BY estimated_gdp DESC 
                LIMIT 5
            """)
            top_countries = [dict(row) for row in cursor.fetchall()]
            
            
            generate_summary_image(total_countries, top_countries, now)
            
            return {
                "message": "Countries data refreshed successfully",
                "total_countries": total_countries
            }
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail={"error": "Internal server error"})

@app.get("/countries")
async def get_countries(
    region: Optional[str] = Query(None),
    currency: Optional[str] = Query(None),
    sort: Optional[str] = Query(None)
):
    
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            
            query = "SELECT * FROM countries WHERE 1=1"
            params = []
            
            if region:
                query += " AND region = ?"
                params.append(region)
            
            if currency:
                query += " AND currency_code = ?"
                params.append(currency)
            
            if sort == "gdp_desc":
                query += " ORDER BY estimated_gdp DESC"
            elif sort == "gdp_asc":
                query += " ORDER BY estimated_gdp ASC"
            
            cursor.execute(query, params)
            countries = [dict(row) for row in cursor.fetchall()]
            
            return countries
    
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail={"error": "Internal server error"})

@app.get("/countries/{name}")
async def get_country(name: str):
    
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM countries WHERE LOWER(name) = LOWER(?)",
                (name,)
            )
            country = cursor.fetchone()
            
            if not country:
                raise HTTPException(status_code=404, detail={"error": "Country not found"})
            
            return dict(country)
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail={"error": "Internal server error"})

@app.delete("/countries/{name}")
async def delete_country(name: str):
  
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM countries WHERE LOWER(name) = LOWER(?)",
                (name,)
            )
            
            if cursor.rowcount == 0:
                raise HTTPException(status_code=404, detail={"error": "Country not found"})
            
            conn.commit()
            return {"message": "Country deleted successfully"}
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail={"error": "Internal server error"})

@app.get("/status")
async def get_status():
    
    try:
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT total_countries, last_refreshed_at FROM refresh_status WHERE id = 1"
            )
            status = cursor.fetchone()
            
            if not status:
                return {
                    "total_countries": 0,
                    "last_refreshed_at": None
                }
            
            return {
                "total_countries": status['total_countries'],
                "last_refreshed_at": status['last_refreshed_at']
            }
    
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail={"error": "Internal server error"})

@app.get("/countries/image")
async def get_summary_image():
    
    image_path = CACHE_DIR / "summary.png"
    
    if not image_path.exists():
        raise HTTPException(status_code=404, detail={"error": "Summary image not found"})
    
    return FileResponse(image_path, media_type="image/png")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)