# Country Currency & Exchange API

A FastAPI-based REST API that fetches country data from external sources, stores it in a local SQLite database, and provides endpoints to query, filter, and visualize country information including exchange rates and estimated GDP.

## Features

- Fetch and refresh country data from REST Countries API
- Retrieve real-time exchange rates from Exchange Rate API
- Calculate estimated GDP based on population and exchange rates
- Filter countries by region and currency
- Sort countries by GDP
- Generate summary report images
- SQLite database for local data persistence

## Requirements

- Python 3.7+
- FastAPI
- httpx
- Pillow (PIL)
- uvicorn

## Installation

```bash
pip install fastapi httpx pillow uvicorn
```

## Running the Application

```bash
python main.py
```

The API will start on `http://localhost:8000`

## API Endpoints

### Refresh Country Data
**POST** `/countries/refresh`

Fetches latest country data and exchange rates from external APIs and updates the database.

**Response:**
```json
{
  "message": "Countries data refreshed successfully",
  "total_countries": 250
}
```

### Get All Countries
**GET** `/countries`

Retrieve all countries with optional filtering and sorting.

**Query Parameters:**
- `region` (optional): Filter by region (e.g., "Europe", "Asia")
- `currency` (optional): Filter by currency code (e.g., "USD", "EUR")
- `sort` (optional): Sort results ("gdp_desc" or "gdp_asc")

**Example:**
```
GET /countries?region=Europe&sort=gdp_desc
```

### Get Single Country
**GET** `/countries/{name}`

Retrieve details for a specific country by name.

**Example:**
```
GET /countries/Nigeria
```

### Delete Country
**DELETE** `/countries/{name}`

Remove a country from the database.

**Example:**
```
DELETE /countries/Nigeria
```

### Get System Status
**GET** `/status`

Returns the total number of countries and last refresh timestamp.

**Response:**
```json
{
  "total_countries": 250,
  "last_refreshed_at": "2025-10-29T10:30:00"
}
```

### Get Summary Image
**GET** `/countries/image`

Returns a PNG image showing a summary report with top 5 countries by GDP.

## Database Schema

The application uses SQLite with two tables:

**countries**
- id, name, capital, region, population
- currency_code, exchange_rate, estimated_gdp
- flag_url, last_refreshed_at

**refresh_status**
- total_countries, last_refreshed_at

## How GDP is Estimated

The estimated GDP is calculated using:
```
GDP = (Population × Random Multiplier) / Exchange Rate
```
Where the random multiplier ranges between 1000-2000.

## External APIs Used

- [REST Countries API](https://restcountries.com/) - Country information
- [Exchange Rate API](https://www.exchangerate-api.com/) - Currency exchange rates

## Notes

- The database file `countries.db` is created automatically on first run
- Summary images are cached in the `cache/` directory
- All timestamps are in UTC
- Country names are case-insensitive for queries and deletions