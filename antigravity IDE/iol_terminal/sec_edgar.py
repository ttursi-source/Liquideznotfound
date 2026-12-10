"""
Official SEC EDGAR Filings, Form 4 Insiders & XBRL Financial Facts client.
Inspired by dgunning/edgartools — uses official SEC JSON & XML APIs directly
with zero heavy dependencies (100% Vercel serverless compatible).
"""

from __future__ import annotations

import asyncio
import time
import xml.etree.ElementTree as ET
from typing import Any

import httpx

SEC_HEADERS = {
    "User-Agent": "HACKIOL-Terminal/1.0 (research@hackiol.app)",
    "Accept-Encoding": "gzip, deflate",
    "Accept": "application/json, application/xml, text/xml, */*",
}

_TICKER_CIK_CACHE: dict[str, Any] = {"ts": 0.0, "map": {}}
_COMPANY_SEC_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _clean_us_ticker(symbol: str) -> str:
    s = (symbol or "").strip().upper()
    if s.endswith(".BA"):
        # Common Argentine ADRs on NYSE/NASDAQ
        adr_map = {
            "YPFD.BA": "YPF",
            "GGAL.BA": "GGAL",
            "BMA.BA": "BMA",
            "BBAR.BA": "BBAR",
            "SUPV.BA": "SUPV",
            "PAM.BA": "PAM",
            "PAMP.BA": "PAM",
            "EDN.BA": "EDN",
            "CEPU.BA": "CEPU",
            "TGSU2.BA": "TGS",
            "TECO2.BA": "TEO",
            "LOMA.BA": "LOMA",
            "CRES.BA": "CRESY",
            "IRSA.BA": "IRS",
            "BIOX.BA": "BIOX",
            "MELI.BA": "MELI",
            "GLOB.BA": "GLOB",
            "VIST.BA": "VIST",
        }
        return adr_map.get(s, s.replace(".BA", ""))
    return s.replace(".", "-")


async def _get_ticker_cik_map(client: httpx.AsyncClient) -> dict[str, dict[str, Any]]:
    now = time.time()
    if _TICKER_CIK_CACHE["map"] and (now - _TICKER_CIK_CACHE["ts"] < 43200):
        return _TICKER_CIK_CACHE["map"]

    r = await client.get("https://www.sec.gov/files/company_tickers.json", headers=SEC_HEADERS)
    r.raise_for_status()
    raw = r.json()
    mapping: dict[str, dict[str, Any]] = {}
    for entry in raw.values():
        t = str(entry.get("ticker", "")).upper().strip()
        cik_int = int(entry.get("cik_str", 0))
        if t and cik_int:
            mapping[t] = {
                "cik": f"{cik_int:010d}",
                "cik_int": cik_int,
                "title": str(entry.get("title", "")),
            }
    _TICKER_CIK_CACHE["ts"] = now
    _TICKER_CIK_CACHE["map"] = mapping
    return mapping


def _extract_xbrl_series(us_gaap: dict[str, Any], tags: list[str], unit_pref: str = "USD") -> list[dict[str, Any]]:
    for tag in tags:
        node = us_gaap.get(tag)
        if not isinstance(node, dict):
            continue
        units = node.get("units", {})
        arr = units.get(unit_pref)
        if not arr and units:
            arr = next(iter(units.values()))
        if not isinstance(arr, list):
            continue
        # Keep annual 10-K / 20-F entries deduplicated by fiscal year
        by_fy: dict[int, dict[str, Any]] = {}
        for row in arr:
            form = str(row.get("form", ""))
            if form not in ("10-K", "20-F", "10-K/A", "20-F/A"):
                continue
            fy = row.get("fy")
            val = row.get("val")
            end = str(row.get("end", ""))
            if not fy or val is None or not end:
                continue
            fp = str(row.get("fp", ""))
            if fp and fp != "FY":
                continue
            # Prefer the latest filed entry for that FY
            prev = by_fy.get(int(fy))
            if not prev or str(row.get("filed", "")) >= prev["filed"]:
                by_fy[int(fy)] = {
                    "fy": int(fy),
                    "end": end,
                    "filed": str(row.get("filed", "")),
                    "val": float(val),
                    "form": form,
                }
        if by_fy:
            years = sorted(by_fy.values(), key=lambda x: x["fy"], reverse=True)[:5]
            return list(reversed(years))
    return []


async def _parse_form4_xml(
    client: httpx.AsyncClient,
    cik_int: int,
    accession: str,
    primary_doc: str,
    filing_date: str,
) -> list[dict[str, Any]]:
    acc_nodash = accession.replace("-", "")
    # Primary doc may include an xsl prefix like "xslF345X05/form4.xml" — strip folder to get raw XML
    raw_doc = primary_doc.split("/")[-1] if "/" in primary_doc else primary_doc
    if not raw_doc.lower().endswith(".xml"):
        return []
    url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{raw_doc}"
    try:
        r = await client.get(url, headers=SEC_HEADERS)
        if r.status_code != 200 or not r.text.lstrip().startswith("<"):
            return []
        root = ET.fromstring(r.text)
    except Exception:
        return []

    owner_name = (root.findtext(".//reportingOwnerId/rptOwnerName") or "").strip()
    officer_title = (root.findtext(".//reportingOwnerRelationship/officerTitle") or "").strip()
    is_director = (root.findtext(".//reportingOwnerRelationship/isDirector") or "").strip() in ("1", "true", "True")
    role = officer_title or ("Director" if is_director else "Insider / 10% Owner")

    txs: list[dict[str, Any]] = []
    for tx in root.findall(".//nonDerivativeTransaction"):
        code = (tx.findtext(".//transactionCoding/transactionCode") or "").strip().upper()
        if code not in ("P", "S", "M", "A"):
            continue
        tx_date = (tx.findtext(".//transactionDate/value") or filing_date).strip()
        try:
            shares = float(tx.findtext(".//transactionAmounts/transactionShares/value") or 0)
        except Exception:
            shares = 0.0
        try:
            price = float(tx.findtext(".//transactionAmounts/transactionPricePerShare/value") or 0)
        except Exception:
            price = 0.0
        acq_disp = (tx.findtext(".//transactionAmounts/transactionAcquiredDisposedCode/value") or "").strip().upper()
        action = "COMPRA" if code == "P" else ("VENTA" if code == "S" else ("EJERCICIO" if code == "M" else "ADJUDICACIÓN"))
        txs.append(
            {
                "date": tx_date,
                "filing_date": filing_date,
                "insider": owner_name or "Ejecutivo SEC",
                "role": role,
                "code": code,
                "action": action,
                "acq_disp": acq_disp,
                "shares": round(shares, 2),
                "price_usd": round(price, 2),
                "value_usd": round(shares * price, 2),
                "url": f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{primary_doc}",
            }
        )
    return txs


async def get_sec_company_filings(symbol: str) -> dict[str, Any]:
    ticker = _clean_us_ticker(symbol)
    now = time.time()
    cached = _COMPANY_SEC_CACHE.get(ticker)
    if cached and (now - cached[0] < 900):
        return cached[1]

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        ticker_map = await _get_ticker_cik_map(client)
        info = ticker_map.get(ticker) or ticker_map.get(ticker.replace("-", ""))
        if not info:
            return {
                "found": False,
                "symbol": ticker,
                "message": f"{ticker} no está registrada como emisor directo en SEC EDGAR (puede ser acción puramente local sin ADR en EE.UU.).",
                "filings": [],
                "insider_trades": [],
                "xbrl_financials": {},
            }

        cik = info["cik"]
        cik_int = info["cik_int"]
        sub_url = f"https://data.sec.gov/submissions/CIK{cik}.json"
        facts_url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

        sub_res, facts_res = await asyncio.gather(
            client.get(sub_url, headers=SEC_HEADERS),
            client.get(facts_url, headers=SEC_HEADERS),
            return_exceptions=True,
        )

        if isinstance(sub_res, Exception) or sub_res.status_code != 200:
            return {
                "found": False,
                "symbol": ticker,
                "cik": cik,
                "message": "SEC EDGAR no devolvió submissions para este CIK en este momento.",
                "filings": [],
                "insider_trades": [],
                "xbrl_financials": {},
            }

        sub = sub_res.json()
        recent = sub.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        report_dates = recent.get("reportDate", [])
        accs = recent.get("accessionNumber", [])
        docs = recent.get("primaryDocument", [])
        descs = recent.get("primaryDocDescription", [])

        important_forms = {"10-K", "10-Q", "8-K", "20-F", "6-K", "4", "DEF 14A", "S-1", "13F-HR", "SC 13G", "SC 13D"}
        filings: list[dict[str, Any]] = []
        form4_targets: list[tuple[str, str, str]] = []

        for i in range(min(len(forms), 120)):
            f_type = str(forms[i])
            acc = str(accs[i]) if i < len(accs) else ""
            doc = str(docs[i]) if i < len(docs) else ""
            f_date = str(dates[i]) if i < len(dates) else ""
            r_date = str(report_dates[i]) if i < len(report_dates) else ""
            desc = str(descs[i]) if i < len(descs) else ""
            acc_nodash = acc.replace("-", "")
            doc_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{doc}" if (acc_nodash and doc) else ""

            if f_type == "4" and len(form4_targets) < 6 and acc and doc:
                form4_targets.append((acc, doc, f_date))

            if f_type in important_forms and len(filings) < 28:
                filings.append(
                    {
                        "form": f_type,
                        "filing_date": f_date,
                        "report_date": r_date,
                        "description": desc or f"SEC Form {f_type}",
                        "accession": acc,
                        "url": doc_url,
                    }
                )

        # Parse up to 6 recent Form 4 XML filings concurrently
        insider_trades: list[dict[str, Any]] = []
        if form4_targets:
            f4_results = await asyncio.gather(
                *[_parse_form4_xml(client, cik_int, a, d, fd) for a, d, fd in form4_targets],
                return_exceptions=True,
            )
            for res in f4_results:
                if isinstance(res, list):
                    insider_trades.extend(res)
            insider_trades.sort(key=lambda x: (x["date"], x["value_usd"]), reverse=True)

        # Parse official XBRL audited annual financials
        xbrl_financials: dict[str, Any] = {}
        if not isinstance(facts_res, Exception) and facts_res.status_code == 200:
            try:
                facts_json = facts_res.json()
                us_gaap = facts_json.get("facts", {}).get("us-gaap", {})
                if not us_gaap:
                    us_gaap = facts_json.get("facts", {}).get("ifrs-full", {})
                xbrl_financials = {
                    "revenue": _extract_xbrl_series(
                        us_gaap,
                        [
                            "RevenueFromContractWithCustomerExcludingAssessedTax",
                            "Revenues",
                            "SalesRevenueNet",
                            "Revenue",
                        ],
                    ),
                    "net_income": _extract_xbrl_series(
                        us_gaap,
                        ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"],
                    ),
                    "operating_cash_flow": _extract_xbrl_series(
                        us_gaap,
                        ["NetCashProvidedByUsedInOperatingActivities", "CashFlowsFromUsedInOperatingActivities"],
                    ),
                    "cash": _extract_xbrl_series(
                        us_gaap,
                        ["CashAndCashEquivalentsAtCarryingValue", "CashAndCashEquivalents"],
                    ),
                    "eps_diluted": _extract_xbrl_series(
                        us_gaap,
                        ["EarningsPerShareDiluted", "DilutedEarningsLossPerShare"],
                        unit_pref="USD/shares",
                    ),
                    "equity": _extract_xbrl_series(
                        us_gaap,
                        ["StockholdersEquity", "Equity"],
                    ),
                }
            except Exception:
                xbrl_financials = {}

        # Summary stats for insider buys vs sells
        buy_val = sum(t["value_usd"] for t in insider_trades if t["code"] == "P")
        sell_val = sum(t["value_usd"] for t in insider_trades if t["code"] == "S")

        result = {
            "found": True,
            "symbol": ticker,
            "cik": cik,
            "name": sub.get("name") or info["title"],
            "sic": sub.get("sic", ""),
            "sic_description": sub.get("sicDescription", ""),
            "exchanges": [e for e in (sub.get("exchanges") or []) if e][:3],
            "fiscal_year_end": sub.get("fiscalYearEnd", ""),
            "sec_url": f"https://www.sec.gov/edgar/browse/?CIK={cik}",
            "filings": filings,
            "insider_trades": insider_trades[:18],
            "insider_summary": {
                "total_txs": len(insider_trades),
                "buy_count": sum(1 for t in insider_trades if t["code"] == "P"),
                "sell_count": sum(1 for t in insider_trades if t["code"] == "S"),
                "buy_value_usd": round(buy_val, 2),
                "sell_value_usd": round(sell_val, 2),
            },
            "xbrl_financials": xbrl_financials,
            "source": "SEC EDGAR Official API (data.sec.gov · inspired by edgartools)",
        }
        _COMPANY_SEC_CACHE[ticker] = (now, result)
        return result
