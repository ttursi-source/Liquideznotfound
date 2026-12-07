"""Build the local Investing.com global equities SQLite + FTS5 database.

Sources:
  1. Investing.com global equities catalog (40,084 stocks across 91 countries)
     via open-source investpy resources CSV.
  2. SEC EDGAR official company_tickers_exchange.json (live US equities & ADRs)
     to enrich exchanges and include newer US listings (e.g. PLTR, ARM, RDDT, VIST, GLOB).

Output:
  data/investing_stocks.db
"""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "investing_stocks.db"

INVESTPY_STOCKS_URL = (
    "https://raw.githubusercontent.com/alvarobartt/investpy/master/investpy/resources/stocks.csv"
)
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
SEC_HEADERS = {"User-Agent": "IOLTerminal research@iolterminal.local"}

# Mapping: investing.com country -> (Spanish display name, Region, Primary Exchange, Yahoo suffix(es))
COUNTRY_META: Dict[str, Tuple[str, str, str, Tuple[str, ...]]] = {
    "united states": ("Estados Unidos", "Norteamérica", "NYSE / NASDAQ", ("",)),
    "canada": ("Canadá", "Norteamérica", "TSX", (".TO", ".V", ".CN")),
    "mexico": ("México", "Latinoamérica", "BMV", (".MX",)),
    "argentina": ("Argentina", "Latinoamérica", "BYMA", (".BA",)),
    "brazil": ("Brasil", "Latinoamérica", "B3", (".SA",)),
    "chile": ("Chile", "Latinoamérica", "BCS", (".SN",)),
    "colombia": ("Colombia", "Latinoamérica", "BVC", (".CL",)),
    "peru": ("Perú", "Latinoamérica", "BVL", (".LM",)),
    "costa rica": ("Costa Rica", "Latinoamérica", "BNV", ("",)),
    "jamaica": ("Jamaica", "Latinoamérica", "JSE", ("",)),
    "venezuela": ("Venezuela", "Latinoamérica", "BVC", (".CR",)),
    "united kingdom": ("Reino Unido", "Europa", "LSE", (".L",)),
    "germany": ("Alemania", "Europa", "XETRA", (".DE", ".F")),
    "france": ("Francia", "Europa", "Euronext Paris", (".PA",)),
    "spain": ("España", "Europa", "BME Madrid", (".MC",)),
    "italy": ("Italia", "Europa", "Borsa Italiana", (".MI",)),
    "netherlands": ("Países Bajos", "Europa", "Euronext Amsterdam", (".AS",)),
    "switzerland": ("Suiza", "Europa", "SIX Swiss", (".SW",)),
    "sweden": ("Suecia", "Europa", "Nasdaq Stockholm", (".ST",)),
    "norway": ("Noruega", "Europa", "Oslo Børs", (".OL",)),
    "denmark": ("Dinamarca", "Europa", "Nasdaq Copenhagen", (".CO",)),
    "finland": ("Finlandia", "Europa", "Nasdaq Helsinki", (".HE",)),
    "belgium": ("Bélgica", "Europa", "Euronext Brussels", (".BR",)),
    "portugal": ("Portugal", "Europa", "Euronext Lisbon", (".LS",)),
    "austria": ("Austria", "Europa", "Wiener Börse", (".VI",)),
    "ireland": ("Irlanda", "Europa", "Euronext Dublin", (".IR",)),
    "poland": ("Polonia", "Europa", "GPW Warsaw", (".WA",)),
    "greece": ("Grecia", "Europa", "ATHEX", (".AT",)),
    "czech republic": ("República Checa", "Europa", "PSE Prague", (".PR",)),
    "hungary": ("Hungría", "Europa", "BSE Budapest", (".BD",)),
    "romania": ("Rumania", "Europa", "BVB Bucharest", (".RO",)),
    "bulgaria": ("Bulgaria", "Europa", "BSE Sofia", ("",)),
    "croatia": ("Croacia", "Europa", "ZSE Zagreb", ("",)),
    "cyprus": ("Chipre", "Europa", "CSE", ("",)),
    "iceland": ("Islandia", "Europa", "Nasdaq Iceland", (".IC",)),
    "luxembourg": ("Luxemburgo", "Europa", "LuxSE", ("",)),
    "malta": ("Malta", "Europa", "MSE", ("",)),
    "bosnia": ("Bosnia y Herzegovina", "Europa", "SASE", ("",)),
    "montenegro": ("Montenegro", "Europa", "MNSE", ("",)),
    "russia": ("Rusia", "Europa", "MOEX", (".ME",)),
    "serbia": ("Serbia", "Europa", "BELEX", ("",)),
    "slovakia": ("Eslovaquia", "Europa", "BSSE", ("",)),
    "slovenia": ("Eslovenia", "Europa", "LJSE", ("",)),
    "turkey": ("Turquía", "Europa", "Borsa Istanbul", (".IS",)),
    "ukraine": ("Ucrania", "Europa", "UX", ("",)),
    "japan": ("Japón", "Asia-Pacífico", "TSE Tokyo", (".T",)),
    "china": ("China", "Asia-Pacífico", "SSE / SZSE", (".SS", ".SZ")),
    "hong kong": ("Hong Kong", "Asia-Pacífico", "HKEX", (".HK",)),
    "south korea": ("Corea del Sur", "Asia-Pacífico", "KRX", (".KS", ".KQ")),
    "taiwan": ("Taiwán", "Asia-Pacífico", "TWSE", (".TW", ".TWO")),
    "india": ("India", "Asia-Pacífico", "NSE / BSE", (".NS", ".BO")),
    "australia": ("Australia", "Asia-Pacífico", "ASX", (".AX",)),
    "new zealand": ("Nueva Zelanda", "Asia-Pacífico", "NZX", (".NZ",)),
    "singapore": ("Singapur", "Asia-Pacífico", "SGX", (".SI",)),
    "malaysia": ("Malasia", "Asia-Pacífico", "Bursa Malaysia", (".KL",)),
    "thailand": ("Tailandia", "Asia-Pacífico", "SET", (".BK",)),
    "indonesia": ("Indonesia", "Asia-Pacífico", "IDX", (".JK",)),
    "philippines": ("Filipinas", "Asia-Pacífico", "PSE", (".PS",)),
    "vietnam": ("Vietnam", "Asia-Pacífico", "HOSE / HNX", (".VN",)),
    "pakistan": ("Pakistán", "Asia-Pacífico", "PSX", (".KA",)),
    "bangladesh": ("Bangladés", "Asia-Pacífico", "DSE", ("",)),
    "sri lanka": ("Sri Lanka", "Asia-Pacífico", "CSE", (".CM",)),
    "kazakhstan": ("Kazajistán", "Asia-Pacífico", "KASE", ("",)),
    "mongolia": ("Mongolia", "Asia-Pacífico", "MSE", ("",)),
    "israel": ("Israel", "Medio Oriente y África", "TASE", (".TA",)),
    "saudi arabia": ("Arabia Saudita", "Medio Oriente y África", "Tadawul", (".SR",)),
    "dubai": ("Emiratos Árabes (Dubái)", "Medio Oriente y África", "DFM", (".AE",)),
    "qatar": ("Catar", "Medio Oriente y África", "QSE", (".QA",)),
    "kuwait": ("Kuwait", "Medio Oriente y África", "Boursa Kuwait", (".KW",)),
    "bahrain": ("Baréin", "Medio Oriente y África", "BHB", ("",)),
    "oman": ("Omán", "Medio Oriente y África", "MSX", ("",)),
    "jordan": ("Jordania", "Medio Oriente y África", "ASE", ("",)),
    "egypt": ("Egipto", "Medio Oriente y África", "EGX", (".CA",)),
    "iraq": ("Irak", "Medio Oriente y África", "ISX", ("",)),
    "lebanon": ("Líbano", "Medio Oriente y África", "BSE", ("",)),
    "palestine": ("Palestina", "Medio Oriente y África", "PEX", ("",)),
    "south africa": ("Sudáfrica", "Medio Oriente y África", "JSE", (".JO",)),
    "nigeria": ("Nigeria", "Medio Oriente y África", "NGX", ("",)),
    "kenya": ("Kenia", "Medio Oriente y África", "NSE Kenya", ("",)),
    "morocco": ("Marruecos", "Medio Oriente y África", "CSE Casablanca", ("",)),
    "tunisia": ("Túnez", "Medio Oriente y África", "BVMT", ("",)),
    "botswana": ("Botsuana", "Medio Oriente y África", "BSE", ("",)),
    "ivory coast": ("Costa de Marfil", "Medio Oriente y África", "BRVM", ("",)),
    "malawi": ("Malaui", "Medio Oriente y África", "MSE", ("",)),
    "mauritius": ("Mauricio", "Medio Oriente y África", "SEM", ("",)),
    "namibia": ("Namibia", "Medio Oriente y África", "NSX", ("",)),
    "rwanda": ("Ruanda", "Medio Oriente y África", "RSE", ("",)),
    "tanzania": ("Tanzania", "Medio Oriente y África", "DSE", ("",)),
    "uganda": ("Uganda", "Medio Oriente y África", "USE", ("",)),
    "zambia": ("Zambia", "Medio Oriente y África", "LuSE", ("",)),
    "zimbabwe": ("Zimbabue", "Medio Oriente y África", "ZSE", ("",)),
}


def compute_yahoo_symbol(symbol: str, country: str) -> str:
    """Map an Investing.com ticker + country to its best Yahoo Finance symbol."""
    raw = (symbol or "").strip().upper()
    c = (country or "").strip().lower()
    if not raw:
        return ""

    if c == "united states":
        # Yahoo Finance uses '-' instead of '.' for US share classes (e.g. BRK.B -> BRK-B)
        return raw.replace(".", "-")

    if c == "china":
        digits = re.sub(r"\D", "", raw)
        if len(digits) == 6:
            return f"{digits}.SS" if digits.startswith(("6", "9")) else f"{digits}.SZ"
        return f"{raw}.SS"

    if c == "hong kong":
        digits = re.sub(r"\D", "", raw)
        if digits and digits == raw:
            return f"{digits.zfill(4)}.HK"
        return f"{raw}.HK"

    if c == "united kingdom":
        # Strip trailing dot on LSE tickers like 'AV.' -> 'AV.L'
        cleaned = raw.rstrip(".")
        return f"{cleaned}.L"

    if c == "canada":
        cleaned = raw.replace("_", "-").replace(".", "-")
        return f"{cleaned}.TO"

    if c == "mexico":
        cleaned = raw.replace(" ", "").replace(".", "")
        return f"{cleaned}.MX"

    if c == "sweden":
        cleaned = raw.replace(" ", "-")
        return f"{cleaned}.ST"

    if c == "denmark":
        cleaned = raw.replace(" ", "-")
        return f"{cleaned}.CO"

    meta = COUNTRY_META.get(c)
    suffix = meta[3][0] if (meta and meta[3]) else ""
    if suffix and not raw.endswith(suffix):
        return f"{raw}{suffix}"
    return raw


def normalize_country_meta(country: str) -> Tuple[str, str, str]:
    c = (country or "").strip().lower()
    if c in COUNTRY_META:
        es, reg, exch, _ = COUNTRY_META[c]
        return es, reg, exch
    return c.title(), "Otros Mercados", "Mercado"


def build_database() -> Dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp_db = DATA_DIR / "investing_stocks.db.tmp"
    if tmp_db.exists():
        tmp_db.unlink()

    print(f"Downloading Investing.com global stocks catalog from {INVESTPY_STOCKS_URL}...")
    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        inv_resp = client.get(INVESTPY_STOCKS_URL)
        inv_resp.raise_for_status()
        inv_rows = list(csv.DictReader(io.StringIO(inv_resp.text)))
        print(f"Loaded {len(inv_rows):,} rows from Investing.com catalog.")

        sec_rows: List[List[Any]] = []
        try:
            sec_resp = client.get(SEC_TICKERS_URL, headers=SEC_HEADERS)
            if sec_resp.status_code == 200:
                sec_rows = sec_resp.json().get("data") or []
                print(f"Loaded {len(sec_rows):,} rows from SEC EDGAR US exchange directory.")
        except Exception as exc:
            print(f"Warning: SEC EDGAR supplement skipped ({exc}).")

    # Map SEC ticker -> (name, exchange) for US exchange enrichment and newer listings
    sec_by_ticker: Dict[str, Tuple[str, str]] = {}
    for row in sec_rows:
        if len(row) < 4:
            continue
        _cik, sec_name, sec_ticker, sec_exch = row[0], row[1], row[2], row[3]
        t = str(sec_ticker or "").strip().upper()
        if not t:
            continue
        exch_str = str(sec_exch or "NYSE / NASDAQ").strip() or "NYSE / NASDAQ"
        name_str = str(sec_name or t).strip()
        if t not in sec_by_ticker:
            sec_by_ticker[t] = (name_str, exch_str)

    records: List[Tuple[str, str, str, str, str, str, str, str, str, str, str, str, str]] = []
    seen_us_symbols = set()
    seen_keys = set()
    investing_count = 0

    for row in inv_rows:
        country = (row.get("country") or "").strip().lower()
        symbol = (row.get("symbol") or "").strip().upper()
        name = (row.get("name") or "").strip()
        full_name = (row.get("full_name") or name or symbol).strip()
        tag = (row.get("tag") or "").strip()
        isin = (row.get("isin") or "").strip().upper()
        inv_id = (row.get("id") or "").strip()
        currency = (row.get("currency") or "").strip().upper()

        if not symbol or not country:
            continue

        dedup_key = (country, symbol, inv_id or full_name)
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        country_es, region, exchange = normalize_country_meta(country)
        yahoo_sym = compute_yahoo_symbol(symbol, country)
        source = "investing.com"

        if country == "united states":
            seen_us_symbols.add(symbol)
            seen_us_symbols.add(yahoo_sym)
            sec_match = sec_by_ticker.get(symbol) or sec_by_ticker.get(yahoo_sym)
            if sec_match:
                exchange = sec_match[1]
                source = "investing.com+sec"

        records.append(
            (
                inv_id,
                symbol,
                yahoo_sym,
                name or full_name or symbol,
                full_name or name or symbol,
                country,
                country_es,
                region,
                exchange,
                currency or "USD",
                isin,
                tag,
                source,
            )
        )
        investing_count += 1

    # Add newer/additional US-listed equities from SEC EDGAR (Nasdaq/NYSE/CBOE) not in 2022 investpy snapshot
    sec_added = 0
    for ticker, (sec_name, sec_exch) in sec_by_ticker.items():
        yahoo_sym = compute_yahoo_symbol(ticker, "united states")
        if ticker in seen_us_symbols or yahoo_sym in seen_us_symbols:
            continue
        # Only include primary exchange-listed US equities/ADRs (avoid obscure OTC duplicates)
        exch_upper = sec_exch.upper()
        if exch_upper not in ("NASDAQ", "NYSE", "CBOE", "NYSE ARCA", "NYSE AMERICAN"):
            continue
        seen_us_symbols.add(ticker)
        seen_us_symbols.add(yahoo_sym)
        clean_name = sec_name.title() if sec_name.isupper() else sec_name
        records.append(
            (
                "",
                ticker,
                yahoo_sym,
                clean_name,
                clean_name,
                "united states",
                "Estados Unidos",
                "Norteamérica",
                sec_exch,
                "USD",
                "",
                "",
                "sec_edgar",
            )
        )
        sec_added += 1

    conn = sqlite3.connect(str(tmp_db))
    cur = conn.cursor()
    cur.executescript(
        """
        PRAGMA journal_mode = OFF;
        PRAGMA synchronous = OFF;

        CREATE TABLE metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE stocks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            investing_id TEXT NOT NULL,
            symbol TEXT NOT NULL,
            yahoo_symbol TEXT NOT NULL,
            name TEXT NOT NULL,
            full_name TEXT NOT NULL,
            country TEXT NOT NULL,
            country_es TEXT NOT NULL,
            region TEXT NOT NULL,
            exchange TEXT NOT NULL,
            currency TEXT NOT NULL,
            isin TEXT NOT NULL,
            investing_tag TEXT NOT NULL,
            source TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE stocks_fts USING fts5(
            symbol,
            yahoo_symbol,
            name,
            full_name,
            isin,
            country,
            country_es,
            exchange,
            content='stocks',
            content_rowid='id',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )

    cur.executemany(
        """
        INSERT INTO stocks (
            investing_id, symbol, yahoo_symbol, name, full_name,
            country, country_es, region, exchange, currency,
            isin, investing_tag, source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        records,
    )

    cur.execute("INSERT INTO stocks_fts(stocks_fts) VALUES('rebuild');")

    cur.executescript(
        """
        CREATE INDEX idx_stocks_symbol ON stocks(symbol);
        CREATE INDEX idx_stocks_yahoo ON stocks(yahoo_symbol);
        CREATE INDEX idx_stocks_country ON stocks(country);
        CREATE INDEX idx_stocks_region ON stocks(region);
        CREATE INDEX idx_stocks_currency ON stocks(currency);
        CREATE INDEX idx_stocks_isin ON stocks(isin);
        CREATE INDEX idx_stocks_inv_id ON stocks(investing_id);
        CREATE INDEX idx_stocks_country_symbol ON stocks(country, symbol);
        """
    )

    countries_count = cur.execute("SELECT COUNT(DISTINCT country) FROM stocks").fetchone()[0]
    currencies_count = cur.execute("SELECT COUNT(DISTINCT currency) FROM stocks").fetchone()[0]
    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    meta_items = [
        ("built_at", built_at),
        ("total_stocks", str(len(records))),
        ("investing_stocks", str(investing_count)),
        ("sec_supplement_stocks", str(sec_added)),
        ("countries_count", str(countries_count)),
        ("currencies_count", str(currencies_count)),
    ]
    cur.executemany("INSERT INTO metadata(key, value) VALUES (?, ?)", meta_items)
    conn.commit()
    cur.execute("ANALYZE;")
    cur.execute("VACUUM;")
    conn.close()

    if DB_PATH.exists():
        DB_PATH.unlink()
    tmp_db.replace(DB_PATH)

    summary = {
        "db_path": str(DB_PATH),
        "size_mb": round(DB_PATH.stat().st_size / (1024 * 1024), 2),
        "total_stocks": len(records),
        "investing_stocks": investing_count,
        "sec_supplement_stocks": sec_added,
        "countries_count": countries_count,
        "currencies_count": currencies_count,
        "built_at": built_at,
    }
    print("Catalog built successfully:", json.dumps(summary, indent=2, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    build_database()
