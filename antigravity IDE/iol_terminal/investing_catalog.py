"""Fast SQLite + FTS5 query layer for the Investing.com global equities catalog (45K+ stocks)."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

BASE_DIR = Path(__file__).parent
DB_PATH = BASE_DIR / "data" / "investing_stocks.db"

# Alternate Yahoo Finance exchange suffixes by Investing.com country key
COUNTRY_ALT_SUFFIXES: Dict[str, List[str]] = {
    "united states": [""],
    "argentina": [".BA"],
    "brazil": [".SA"],
    "canada": [".TO", ".V", ".CN", ".NE"],
    "mexico": [".MX"],
    "chile": [".SN"],
    "colombia": [".CL"],
    "peru": [".LM"],
    "united kingdom": [".L"],
    "germany": [".DE", ".F", ".MU", ".HM"],
    "france": [".PA"],
    "spain": [".MC"],
    "italy": [".MI"],
    "netherlands": [".AS"],
    "switzerland": [".SW"],
    "sweden": [".ST"],
    "norway": [".OL"],
    "denmark": [".CO"],
    "finland": [".HE"],
    "belgium": [".BR"],
    "portugal": [".LS"],
    "austria": [".VI"],
    "ireland": [".IR"],
    "poland": [".WA"],
    "greece": [".AT"],
    "czech republic": [".PR"],
    "hungary": [".BD"],
    "romania": [".RO"],
    "turkey": [".IS"],
    "japan": [".T"],
    "china": [".SS", ".SZ"],
    "hong kong": [".HK"],
    "south korea": [".KS", ".KQ"],
    "taiwan": [".TW", ".TWO"],
    "india": [".NS", ".BO"],
    "australia": [".AX"],
    "new zealand": [".NZ"],
    "singapore": [".SI"],
    "malaysia": [".KL"],
    "thailand": [".BK"],
    "indonesia": [".JK"],
    "philippines": [".PS"],
    "vietnam": [".VN"],
    "israel": [".TA"],
    "saudi arabia": [".SR"],
    "qatar": [".QA"],
    "egypt": [".CA"],
    "south africa": [".JO"],
}

# Preferred markets when multiple global stocks share the exact same bare ticker
COUNTRY_PRIORITY: Dict[str, int] = {
    "united states": 1,
    "argentina": 2,
    "brazil": 3,
    "united kingdom": 4,
    "germany": 5,
    "france": 6,
    "spain": 7,
    "japan": 8,
    "canada": 9,
    "mexico": 10,
    "switzerland": 11,
    "netherlands": 12,
    "italy": 13,
    "hong kong": 14,
    "china": 15,
    "australia": 16,
    "india": 17,
    "south korea": 18,
    "taiwan": 19,
}

REGION_ORDER: List[str] = [
    "Latinoamérica",
    "Norteamérica",
    "Europa",
    "Asia-Pacífico",
    "Medio Oriente y África",
    "Otros Mercados",
]

_SUMMARY_CACHE: Optional[Dict[str, Any]] = None


def _connect() -> Optional[sqlite3.Connection]:
    if not DB_PATH.exists():
        return None
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _build_investing_url(tag: str, symbol: str) -> str:
    clean_tag = (tag or "").strip().lstrip("/")
    if clean_tag:
        return f"https://www.investing.com/equities/{clean_tag}"
    return f"https://www.investing.com/search/?q={quote(symbol or '')}"


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    tag = row["investing_tag"] or ""
    symbol = row["symbol"] or ""
    return {
        "id": row["id"],
        "investing_id": row["investing_id"] or "",
        "symbol": symbol,
        "yahoo_symbol": row["yahoo_symbol"] or symbol,
        "name": row["name"] or symbol,
        "full_name": row["full_name"] or row["name"] or symbol,
        "country": row["country"] or "",
        "country_es": row["country_es"] or "",
        "region": row["region"] or "",
        "exchange": row["exchange"] or "",
        "currency": row["currency"] or "",
        "isin": row["isin"] or "",
        "investing_tag": tag,
        "investing_url": _build_investing_url(tag, symbol),
        "source": row["source"] or "investing.com",
    }


def _build_fts_match(query: str) -> str:
    """Safely convert user input into an FTS5 prefix MATCH expression."""
    tokens = re.findall(r"[0-9A-Za-zÀ-ÿ]+", query.strip())
    if not tokens:
        return ""
    # Prefix search each token safely quoted
    parts = [f'"{tok}"*' for tok in tokens[:6]]
    return " AND ".join(parts)


def get_catalog_summary() -> Dict[str, Any]:
    global _SUMMARY_CACHE
    if _SUMMARY_CACHE is not None:
        return _SUMMARY_CACHE

    conn = _connect()
    if conn is None:
        return {
            "available": False,
            "total_stocks": 0,
            "investing_stocks": 0,
            "sec_supplement_stocks": 0,
            "countries_count": 0,
            "currencies_count": 0,
            "built_at": None,
            "regions": [],
            "countries": [],
            "currencies": [],
        }

    try:
        meta = dict(conn.execute("SELECT key, value FROM metadata").fetchall())
        reg_rows = conn.execute(
            "SELECT region, COUNT(*) AS cnt FROM stocks GROUP BY region"
        ).fetchall()
        reg_map = {r["region"]: r["cnt"] for r in reg_rows}
        regions = [
            {"region": reg, "count": reg_map[reg]}
            for reg in REGION_ORDER
            if reg in reg_map
        ]
        for reg, cnt in reg_map.items():
            if reg not in REGION_ORDER:
                regions.append({"region": reg, "count": cnt})

        country_rows = conn.execute(
            """
            SELECT country, country_es, region, MIN(exchange) AS exchange, COUNT(*) AS cnt
            FROM stocks
            GROUP BY country, country_es, region
            ORDER BY country_es ASC
            """
        ).fetchall()
        countries = [
            {
                "country": r["country"],
                "country_es": r["country_es"],
                "region": r["region"],
                "exchange": r["exchange"],
                "count": r["cnt"],
            }
            for r in country_rows
        ]

        curr_rows = conn.execute(
            """
            SELECT currency, COUNT(*) AS cnt
            FROM stocks
            WHERE currency != ''
            GROUP BY currency
            ORDER BY cnt DESC
            """
        ).fetchall()
        currencies = [{"currency": r["currency"], "count": r["cnt"]} for r in curr_rows]

        _SUMMARY_CACHE = {
            "available": True,
            "total_stocks": int(meta.get("total_stocks", 0)),
            "investing_stocks": int(meta.get("investing_stocks", 0)),
            "sec_supplement_stocks": int(meta.get("sec_supplement_stocks", 0)),
            "countries_count": int(meta.get("countries_count", len(countries))),
            "currencies_count": int(meta.get("currencies_count", len(currencies))),
            "built_at": meta.get("built_at"),
            "regions": regions,
            "countries": countries,
            "currencies": currencies,
        }
        return _SUMMARY_CACHE
    finally:
        conn.close()


def search_catalog(query: str, limit: int = 16) -> List[Dict[str, Any]]:
    """Fast local search across all 45K+ Investing.com stocks (symbol, name, ISIN, country)."""
    q = (query or "").strip()
    if not q:
        return []
    conn = _connect()
    if conn is None:
        return []

    q_upper = q.upper()
    results: List[Dict[str, Any]] = []
    seen_ids = set()

    try:
        # 1. Exact matches on symbol, yahoo_symbol, or ISIN
        exact_rows = conn.execute(
            """
            SELECT * FROM stocks
            WHERE symbol = ? OR yahoo_symbol = ? OR isin = ?
            LIMIT 40
            """,
            (q_upper, q_upper, q_upper),
        ).fetchall()
        exact_sorted = sorted(
            exact_rows,
            key=lambda r: (
                0 if r["yahoo_symbol"] == q_upper else 1,
                COUNTRY_PRIORITY.get(r["country"], 99),
                0 if r["source"].startswith("investing") else 1,
                r["symbol"],
            ),
        )
        for r in exact_sorted:
            if r["id"] not in seen_ids:
                seen_ids.add(r["id"])
                results.append(_row_to_dict(r))
                if len(results) >= limit:
                    return results

        # 2. Prefix matches on symbol / yahoo_symbol (if query looks ticker-like)
        if " " not in q_upper and len(q_upper) <= 12:
            pref_rows = conn.execute(
                """
                SELECT * FROM stocks
                WHERE (symbol LIKE ? OR yahoo_symbol LIKE ?)
                LIMIT 50
                """,
                (f"{q_upper}%", f"{q_upper}%"),
            ).fetchall()
            pref_sorted = sorted(
                pref_rows,
                key=lambda r: (
                    len(r["symbol"]),
                    COUNTRY_PRIORITY.get(r["country"], 99),
                    r["symbol"],
                ),
            )
            for r in pref_sorted:
                if r["id"] not in seen_ids:
                    seen_ids.add(r["id"])
                    results.append(_row_to_dict(r))
                    if len(results) >= limit:
                        return results

        # 3. Full-text FTS5 search on name, full_name, symbol, country, ISIN
        fts_expr = _build_fts_match(q)
        if fts_expr:
            fts_rows = conn.execute(
                """
                SELECT s.*
                FROM stocks_fts f
                JOIN stocks s ON s.id = f.rowid
                WHERE stocks_fts MATCH ?
                ORDER BY bm25(stocks_fts, 8.0, 8.0, 5.0, 3.0, 6.0, 1.0, 1.0, 1.0)
                LIMIT 60
                """,
                (fts_expr,),
            ).fetchall()
            fts_sorted = sorted(
                fts_rows,
                key=lambda r: (
                    0 if r["name"].upper().startswith(q_upper) else 1,
                    COUNTRY_PRIORITY.get(r["country"], 50),
                ),
            )
            for r in fts_sorted:
                if r["id"] not in seen_ids:
                    seen_ids.add(r["id"])
                    results.append(_row_to_dict(r))
                    if len(results) >= limit:
                        return results

        return results
    finally:
        conn.close()


def lookup_catalog_candidates(query_or_symbol: str) -> List[Dict[str, Any]]:
    """Find best catalog matches for live Yahoo Finance resolution and Investing.com metadata."""
    q = (query_or_symbol or "").strip()
    if not q:
        return []
    conn = _connect()
    if conn is None:
        return []

    q_upper = q.upper()
    try:
        rows = conn.execute(
            """
            SELECT * FROM stocks
            WHERE yahoo_symbol = ? OR symbol = ? OR isin = ? OR investing_id = ?
            LIMIT 25
            """,
            (q_upper, q_upper, q_upper, q),
        ).fetchall()
        if not rows:
            return []
        rows_sorted = sorted(
            rows,
            key=lambda r: (
                0 if r["yahoo_symbol"] == q_upper else 1,
                0 if r["isin"] == q_upper else 1,
                COUNTRY_PRIORITY.get(r["country"], 99),
                0 if r["investing_tag"] else 1,
            ),
        )
        return [_row_to_dict(r) for r in rows_sorted]
    finally:
        conn.close()


def get_alternate_yahoo_symbols(symbol: str, country: str) -> List[str]:
    """Return ordered list of candidate Yahoo Finance symbols for a given Investing.com stock."""
    raw = (symbol or "").strip().upper()
    c = (country or "").strip().lower()
    if not raw:
        return []

    base = raw.rstrip(".")
    out: List[str] = []
    suffixes = COUNTRY_ALT_SUFFIXES.get(c, [""])
    for suf in suffixes:
        if c == "united states":
            cand = base.replace(".", "-")
        elif c == "hong kong" and base.isdigit():
            cand = f"{base.zfill(4)}{suf}"
        elif suf and not base.endswith(suf):
            cand = f"{base}{suf}"
        else:
            cand = base
        if cand not in out:
            out.append(cand)
    if base not in out:
        out.append(base)
    return out


def query_catalog_stocks(
    q: str = "",
    country: str = "all",
    region: str = "all",
    currency: str = "all",
    letter: str = "all",
    sort: str = "symbol",
    order: str = "asc",
    page: int = 1,
    page_size: int = 50,
) -> Dict[str, Any]:
    """Paginated, filtered, and sortable query over the entire 45K+ Investing.com catalog."""
    conn = _connect()
    if conn is None:
        return {
            "available": False,
            "total": 0,
            "page": 1,
            "page_size": page_size,
            "total_pages": 0,
            "items": [],
        }

    page = max(1, int(page))
    page_size = max(10, min(200, int(page_size)))
    offset = (page - 1) * page_size

    sort_map = {
        "symbol": "s.symbol",
        "name": "s.name",
        "country": "s.country_es",
        "country_es": "s.country_es",
        "exchange": "s.exchange",
        "currency": "s.currency",
        "isin": "s.isin",
    }
    sort_col = sort_map.get((sort or "symbol").strip().lower(), "s.symbol")
    order_dir = "DESC" if (order or "asc").strip().lower() == "desc" else "ASC"

    where_clauses: List[str] = []
    params: List[Any] = []
    use_fts = False

    q_clean = (q or "").strip()
    fts_expr = _build_fts_match(q_clean) if q_clean else ""
    if fts_expr:
        use_fts = True
        where_clauses.append("stocks_fts MATCH ?")
        params.append(fts_expr)
    elif q_clean:
        like_val = f"%{q_clean}%"
        where_clauses.append("(s.symbol LIKE ? OR s.name LIKE ? OR s.full_name LIKE ? OR s.isin LIKE ?)")
        params.extend([like_val, like_val, like_val, like_val])

    c_clean = (country or "all").strip().lower()
    if c_clean and c_clean != "all":
        where_clauses.append("s.country = ?")
        params.append(c_clean)

    r_clean = (region or "all").strip()
    if r_clean and r_clean.lower() != "all":
        where_clauses.append("s.region = ?")
        params.append(r_clean)

    cur_clean = (currency or "all").strip().upper()
    if cur_clean and cur_clean != "ALL":
        where_clauses.append("s.currency = ?")
        params.append(cur_clean)

    l_clean = (letter or "all").strip().upper()
    if l_clean and l_clean != "ALL":
        if l_clean == "0-9":
            where_clauses.append("SUBSTR(s.symbol, 1, 1) BETWEEN '0' AND '9'")
        elif len(l_clean) == 1 and l_clean.isalpha():
            where_clauses.append("s.symbol LIKE ?")
            params.append(f"{l_clean}%")

    from_sql = (
        "FROM stocks_fts JOIN stocks s ON s.id = stocks_fts.rowid"
        if use_fts
        else "FROM stocks s"
    )
    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    if use_fts and (sort or "").strip().lower() in ("", "relevance"):
        order_sql = "ORDER BY bm25(stocks_fts, 8.0, 8.0, 5.0, 3.0, 6.0, 1.0, 1.0, 1.0), s.symbol ASC"
    else:
        order_sql = f"ORDER BY {sort_col} COLLATE NOCASE {order_dir}, s.symbol ASC"

    try:
        total = conn.execute(f"SELECT COUNT(*) {from_sql} {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT s.* {from_sql} {where_sql} {order_sql} LIMIT ? OFFSET ?",
            [*params, page_size, offset],
        ).fetchall()
        total_pages = (total + page_size - 1) // page_size if total > 0 else 0
        return {
            "available": True,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "items": [_row_to_dict(r) for r in rows],
        }
    finally:
        conn.close()
