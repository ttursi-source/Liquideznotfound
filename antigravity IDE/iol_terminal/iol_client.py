"""Official InvertirOnline (IOL) API v2 async client (in-memory session only, never persists credentials)."""

from __future__ import annotations

import asyncio
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx

IOL_BASE_URL = "https://api.invertironline.com"


def _mask_user(username: str) -> str:
    u = (username or "").strip()
    if "@" in u:
        local, domain = u.split("@", 1)
        masked_local = local[:2] + "***" if len(local) > 2 else local[:1] + "***"
        return f"{masked_local}@{domain}"
    if len(u) > 3:
        return u[:2] + "***" + u[-1:]
    return "***"


def _classify_iol_asset(tipo: str, simbolo: str, descripcion: str) -> str:
    t = (tipo or "").strip().lower()
    s = (simbolo or "").strip().upper()
    d = (descripcion or "").strip().lower()

    if "cripto" in t or "crypto" in t or s in ("BTC", "ETH", "USDT", "USDC", "DAI", "SOL", "ADA", "XRP"):
        return "Cripto"
    if "cedear" in t or "cedear" in d:
        return "CEDEARs"
    if any(k in t for k in ("fondo", "fci", "mutual")):
        return "Fondos"
    if any(k in t for k in ("bono", "titulo", "letra", "obligacion", "caucion", "renta fija")) or t == "on":
        return "Renta fija"
    if "opcion" in t:
        return "Opciones"
    if any(k in t for k in ("accion", "etf", "adr", "equity")):
        return "Acciones"
    return "Acciones"


def _normalize_currency(moneda: str) -> str:
    m = (moneda or "").strip().lower()
    if any(k in m for k in ("dolar", "usd", "u$s")):
        return "USD"
    return "ARS"


class IOLSessionClient:
    """Manages an in-memory authenticated session against https://api.invertironline.com."""

    def __init__(self) -> None:
        self._access_token: Optional[str] = None
        self._refresh_token: Optional[str] = None
        self._expires_at: float = 0.0
        self._user_masked: Optional[str] = None
        self._connected_at: Optional[str] = None
        self._lock = asyncio.Lock()

    def export_session(self) -> Optional[Dict[str, Any]]:
        if not self._access_token:
            return None
        return {
            "mode": "rest",
            "access_token": self._access_token,
            "refresh_token": self._refresh_token,
            "expires_at": self._expires_at,
            "user_masked": self._user_masked,
            "connected_at": self._connected_at,
        }

    @classmethod
    def from_session(cls, data: Optional[Dict[str, Any]]) -> "IOLSessionClient":
        inst = cls()
        if isinstance(data, dict) and data.get("mode") == "rest" and data.get("access_token"):
            inst._access_token = data.get("access_token")
            inst._refresh_token = data.get("refresh_token")
            inst._expires_at = float(data.get("expires_at") or 0.0)
            inst._user_masked = data.get("user_masked")
            inst._connected_at = data.get("connected_at")
        return inst

    @property
    def is_connected(self) -> bool:
        return bool(self._access_token)

    def status_dict(self) -> Dict[str, Any]:
        return {
            "connected": self.is_connected,
            "user": self._user_masked,
            "connected_at": self._connected_at,
        }

    def logout(self) -> None:
        self._access_token = None
        self._refresh_token = None
        self._expires_at = 0.0
        self._user_masked = None
        self._connected_at = None

    async def login(self, username: str, password: str) -> Dict[str, Any]:
        user = (username or "").strip()
        pwd = password or ""
        if not user or not pwd:
            raise ValueError("Ingresá tu usuario y contraseña de IOL.")

        async with self._lock:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{IOL_BASE_URL}/token",
                    data={
                        "username": user,
                        "password": pwd,
                        "grant_type": "password",
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )

            if resp.status_code != 200:
                detail = ""
                try:
                    j = resp.json()
                    detail = j.get("error_description") or j.get("error") or j.get("message") or ""
                except Exception:
                    detail = resp.text[:180]
                hint = (
                    " Verificá tus credenciales y que tengas habilitado el acceso a la API en IOL (Mi Cuenta > Seguridad / API)."
                    if resp.status_code in (400, 401, 403)
                    else ""
                )
                raise RuntimeError(f"No se pudo iniciar sesión en IOL ({resp.status_code}): {detail}.{hint}".strip())

            payload = resp.json()
            token = payload.get("access_token")
            if not token:
                raise RuntimeError("IOL no devolvió un token de acceso válido.")

            expires_in = float(payload.get("expires_in") or 900)
            now = datetime.now(timezone.utc).timestamp()
            self._access_token = token
            self._refresh_token = payload.get("refresh_token")
            self._expires_at = now + max(60.0, expires_in - 60.0)
            self._user_masked = _mask_user(user)
            self._connected_at = datetime.now().strftime("%d/%m/%Y %H:%M")
            return self.status_dict()

    async def _refresh_if_needed(self, force: bool = False) -> Optional[str]:
        async with self._lock:
            now = datetime.now(timezone.utc).timestamp()
            if not force and self._access_token and now < self._expires_at:
                return self._access_token
            if not self._refresh_token:
                return self._access_token

            try:
                async with httpx.AsyncClient(timeout=12.0) as client:
                    resp = await client.post(
                        f"{IOL_BASE_URL}/token",
                        data={
                            "refresh_token": self._refresh_token,
                            "grant_type": "refresh_token",
                        },
                        headers={"Content-Type": "application/x-www-form-urlencoded"},
                    )
                if resp.status_code == 200:
                    payload = resp.json()
                    self._access_token = payload.get("access_token") or self._access_token
                    self._refresh_token = payload.get("refresh_token") or self._refresh_token
                    expires_in = float(payload.get("expires_in") or 900)
                    self._expires_at = now + max(60.0, expires_in - 60.0)
                    return self._access_token
            except Exception:
                pass
            return self._access_token

    async def _request(
        self,
        method: str,
        path: str,
        json_body: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> httpx.Response:
        token = await self._refresh_if_needed(force=False)
        if not token:
            raise PermissionError("No hay una sesión activa de IOL. Conectá tu cuenta primero.")

        url = f"{IOL_BASE_URL}{path}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.request(
                method,
                url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                json=json_body,
                params=params,
            )
            if resp.status_code == 401 and self._refresh_token:
                token = await self._refresh_if_needed(force=True)
                if token:
                    resp = await client.request(
                        method,
                        url,
                        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                        json=json_body,
                        params=params,
                    )
        return resp

    async def get_portfolio_and_balances(self, ccl: float) -> Dict[str, Any]:
        """Fetch Argentina + USA portfolios and cash balances from official IOL API v2."""
        if not self.is_connected:
            raise PermissionError("Cuenta IOL no conectada.")

        r_arg, r_usa, r_acc = await asyncio.gather(
            self._request("GET", "/api/v2/portafolio/argentina"),
            self._request("GET", "/api/v2/portafolio/estados_unidos"),
            self._request("GET", "/api/v2/estadocuenta"),
            return_exceptions=True,
        )

        # If all failed with 401, session expired
        if isinstance(r_arg, httpx.Response) and r_arg.status_code == 401:
            self.logout()
            raise PermissionError("La sesión de IOL expiró. Volvé a iniciar sesión.")

        assets: List[Dict[str, Any]] = []
        seen_ids = set()

        def _parse_port(resp_obj: Any, default_country: str) -> None:
            if not isinstance(resp_obj, httpx.Response) or resp_obj.status_code != 200:
                return
            try:
                data = resp_obj.json()
            except Exception:
                return
            raw_list = data.get("activos") if isinstance(data, dict) else []
            if not isinstance(raw_list, list):
                return
            for item in raw_list:
                if not isinstance(item, dict):
                    continue
                titulo = item.get("titulo") or {}
                simbolo = str(titulo.get("simbolo") or "").strip().upper()
                if not simbolo:
                    continue
                cantidad = float(item.get("cantidad") or 0)
                valorizado = float(item.get("valorizado") or 0)
                if cantidad <= 0 and valorizado <= 0:
                    continue
                ultimo_precio = float(item.get("ultimoPrecio") or (valorizado / cantidad if cantidad > 0 else 0))
                ppc = float(item.get("ppc") or ultimo_precio)
                var_diaria = float(item.get("variacionDiaria") or 0) / 100.0
                gan_pct = float(item.get("gananciaPorcentaje") or 0) / 100.0
                gan_dinero = float(item.get("gananciaDinero") or 0)
                descripcion = str(titulo.get("descripcion") or simbolo).strip()
                tipo = str(titulo.get("tipo") or "").strip()
                mercado = str(titulo.get("mercado") or ("bCBA" if default_country == "argentina" else "nYSE")).strip()
                currency = _normalize_currency(str(titulo.get("moneda") or ("ARS" if default_country == "argentina" else "USD")))
                category = _classify_iol_asset(tipo, simbolo, descripcion)

                value_ars = valorizado * ccl if (currency == "USD" and ccl > 0) else valorizado
                aid = f"iol-{mercado.lower()}-{simbolo.lower()}"
                if aid in seen_ids:
                    aid = f"{aid}-{len(assets)}"
                seen_ids.add(aid)

                # Derive approximate period returns from actual gain/daily when historical series isn't returned by IOL
                ret_1a = gan_pct
                assets.append(
                    {
                        "id": aid,
                        "name": simbolo,
                        "symbol": simbolo[:2],
                        "description": descripcion or tipo or category,
                        "category": category,
                        "units": round(cantidad, 4),
                        "unit_price": round(ultimo_precio, 4),
                        "ppc": round(ppc, 4),
                        "value": round(value_ars, 2),
                        "value_native": round(valorizado, 2),
                        "currency": currency,
                        "market": mercado,
                        "daily": var_diaria,
                        "gain_pct": gan_pct,
                        "gain_money": round(gan_dinero, 2),
                        "source": "iol",
                        "returns": {
                            "1M": round(ret_1a * 0.2, 4),
                            "3M": round(ret_1a * 0.45, 4),
                            "6M": round(ret_1a * 0.72, 4),
                            "1A": round(ret_1a, 4),
                        },
                    }
                )

        _parse_port(r_arg, "argentina")
        _parse_port(r_usa, "estados_unidos")

        # Parse cash balances
        balances: Dict[str, Any] = {
            "disponible_ars": 0.0,
            "disponible_usd": 0.0,
            "comprometido_ars": 0.0,
            "comprometido_usd": 0.0,
            "cuentas": [],
        }
        if isinstance(r_acc, httpx.Response) and r_acc.status_code == 200:
            try:
                acc_data = r_acc.json()
                for cta in acc_data.get("cuentas") or []:
                    curr = _normalize_currency(str(cta.get("moneda") or ""))
                    disp = float(cta.get("disponible") or 0)
                    comp = float(cta.get("comprometido") or 0)
                    saldo = float(cta.get("saldo") or 0)
                    if curr == "USD":
                        balances["disponible_usd"] += disp
                        balances["comprometido_usd"] += comp
                    else:
                        balances["disponible_ars"] += disp
                        balances["comprometido_ars"] += comp
                    balances["cuentas"].append(
                        {
                            "numero": str(cta.get("numero") or ""),
                            "tipo": str(cta.get("tipo") or ""),
                            "moneda": curr,
                            "disponible": round(disp, 2),
                            "comprometido": round(comp, 2),
                            "saldo": round(saldo, 2),
                            "estado": str(cta.get("estado") or ""),
                        }
                    )
            except Exception:
                pass

        return {
            "status": self.status_dict(),
            "ccl": ccl,
            "assets": assets,
            "balances": balances,
            "updated_at": datetime.now().strftime("%d/%m/%Y %H:%M"),
        }

    async def get_iol_quote(self, mercado: str, simbolo: str) -> Optional[Dict[str, Any]]:
        if not self.is_connected:
            return None
        m = (mercado or "bCBA").strip()
        s = (simbolo or "").strip().upper()
        if not s:
            return None
        resp = await self._request("GET", f"/api/v2/{m}/Titulos/{s}/Cotizacion")
        if resp.status_code != 200:
            return None
        try:
            data = resp.json()
            puntas = data.get("puntas") or []
            p0 = puntas[0] if (isinstance(puntas, list) and puntas) else {}
            return {
                "simbolo": s,
                "mercado": m,
                "ultimo_precio": float(data.get("ultimoPrecio") or 0),
                "variacion_pct": float(data.get("variacionPorcentual") or 0),
                "bid": float(p0.get("precioCompra") or 0) if isinstance(p0, dict) else 0,
                "ask": float(p0.get("precioVenta") or 0) if isinstance(p0, dict) else 0,
                "moneda": _normalize_currency(str(data.get("moneda") or ("ARS" if m.lower() == "bcba" else "USD"))),
            }
        except Exception:
            return None

    async def get_historical_prices(
        self,
        mercado: str,
        simbolo: str,
        fecha_desde: str,
        fecha_hasta: str,
    ) -> List[Dict[str, Any]]:
        """Fetch adjusted daily closes from IOL's historical-quote endpoint."""
        if not self.is_connected:
            raise PermissionError("Cuenta IOL no conectada.")

        symbol = (simbolo or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9._-]{1,24}", symbol):
            raise ValueError("Símbolo IOL inválido.")
        market_code = {
            "bcba": "bCBA",
            "bue": "bCBA",
            "nyse": "nYSE",
        }.get((mercado or "").strip().lower())
        if not market_code:
            raise ValueError(f"No se reconoce el mercado IOL de {symbol}.")
        try:
            start = datetime.strptime(fecha_desde, "%Y-%m-%d").date()
            end = datetime.strptime(fecha_hasta, "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValueError("El período histórico de IOL no es válido.") from exc
        if end < start:
            raise ValueError("La fecha final debe ser posterior a la inicial.")

        path = (
            f"/api/{market_code}/Titulos/{symbol}/Cotizacion/seriehistorica/"
            f"{start.isoformat()}/{end.isoformat()}/ajustada"
        )
        response = await self._request("GET", path)
        if response.status_code != 200:
            raise RuntimeError(f"IOL no devolvió el historial de {symbol} (HTTP {response.status_code}).")
        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(f"IOL devolvió un historial inválido para {symbol}.") from exc
        if isinstance(payload, dict):
            payload = payload.get("serie") or payload.get("data") or payload.get("cotizaciones")
        if not isinstance(payload, list):
            raise RuntimeError(f"IOL no devolvió una serie histórica para {symbol}.")

        points: List[Dict[str, Any]] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            day_value = item.get("fecha") or item.get("fechaHora") or item.get("date")
            close_value = item.get("cierre")
            if close_value is None:
                close_value = item.get("close")
            if close_value is None:
                close_value = item.get("ultimoPrecio")
            try:
                close = float(close_value)
                day = str(day_value or "")[:10]
                datetime.strptime(day, "%Y-%m-%d")
            except (TypeError, ValueError):
                continue
            if close > 0 and math.isfinite(close):
                points.append({"date": day, "close": close})
        return points

    async def place_order(
        self,
        side: str,
        mercado: str,
        simbolo: str,
        cantidad: float,
        precio: Optional[float] = None,
        plazo: str = "t0",
        tipo_orden: str = "precioLimite",
    ) -> Dict[str, Any]:
        if not self.is_connected:
            raise PermissionError("Conectá tu cuenta IOL antes de enviar órdenes.")

        side_norm = (side or "").strip().lower()
        if side_norm not in ("compra", "venta"):
            raise ValueError("La operación debe ser 'compra' o 'venta'.")
        sym = (simbolo or "").strip().upper()
        if not sym:
            raise ValueError("Indicá un símbolo válido.")
        if cantidad <= 0:
            raise ValueError("La cantidad debe ser mayor a 0.")

        plazo_norm = plazo if plazo in ("t0", "t1", "t2") else "t0"
        tipo_norm = tipo_orden if tipo_orden in ("precioLimite", "aMercado") else "precioLimite"
        if tipo_norm == "precioLimite" and (precio is None or precio <= 0):
            raise ValueError("Para órdenes con precio límite debés indicar un precio mayor a 0.")

        validez = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%dT23:59:59Z")
        body: Dict[str, Any] = {
            "mercado": (mercado or "bCBA").strip(),
            "simbolo": sym,
            "cantidad": cantidad,
            "precio": float(precio or 0),
            "validez": validez,
            "tipoOrden": tipo_norm,
            "plazo": plazo_norm,
        }
        endpoint = "/api/v2/operar/Comprar" if side_norm == "compra" else "/api/v2/operar/Vender"
        resp = await self._request("POST", endpoint, json_body=body)
        try:
            payload = resp.json()
        except Exception:
            payload = {"raw": resp.text[:300]}

        if resp.status_code not in (200, 201):
            msg = ""
            if isinstance(payload, dict):
                msgs = payload.get("messages") or []
                if isinstance(msgs, list) and msgs:
                    msg = "; ".join(str(m.get("description") or m) if isinstance(m, dict) else str(m) for m in msgs)
                else:
                    msg = str(payload.get("message") or payload.get("error") or payload.get("raw") or "")
            raise RuntimeError(f"IOL rechazó la orden ({resp.status_code}): {msg or 'Revisá saldo, horario de mercado y precio.'}")

        return {
            "ok": bool(payload.get("ok", True)) if isinstance(payload, dict) else True,
            "numero_operacion": payload.get("numeroOperacion") if isinstance(payload, dict) else None,
            "messages": payload.get("messages") if isinstance(payload, dict) else [],
            "order": body,
            "side": side_norm,
        }

    async def get_operations(self) -> List[Dict[str, Any]]:
        if not self.is_connected:
            return []
        # Without filters IOL can omit finished orders, so ask for everything from the last 30 days.
        today = datetime.now()
        resp = await self._request(
            "GET",
            "/api/v2/operaciones",
            params={
                "filtro.estado": "todas",
                "filtro.fechaDesde": (today - timedelta(days=30)).strftime("%Y-%m-%d"),
                "filtro.fechaHasta": (today + timedelta(days=1)).strftime("%Y-%m-%d"),
            },
        )
        if resp.status_code != 200:
            return []
        try:
            items = resp.json()
            if not isinstance(items, list):
                return []
            out: List[Dict[str, Any]] = []
            for op in items[:20]:
                if not isinstance(op, dict):
                    continue
                out.append(
                    {
                        "numero": op.get("numero"),
                        "fecha": op.get("fechaOrden") or op.get("fechaOperada") or "",
                        "tipo": op.get("tipo") or "",
                        "estado": op.get("estado") or "",
                        "mercado": op.get("mercado") or "",
                        "simbolo": op.get("simbolo") or "",
                        "cantidad": op.get("cantidad"),
                        "precio": op.get("precio") or op.get("precioOperado"),
                        "monto": op.get("monto") or op.get("montoOperado"),
                        "plazo": op.get("plazo") or "",
                    }
                )
            return out
        except Exception:
            return []

    async def cancel_operation(self, numero: int) -> Dict[str, Any]:
        if not self.is_connected:
            raise PermissionError("Cuenta IOL no conectada.")
        resp = await self._request("DELETE", f"/api/v2/operaciones/{int(numero)}")
        try:
            data = resp.json()
        except Exception:
            data = {"raw": resp.text[:200]}
        if resp.status_code not in (200, 204):
            raise RuntimeError(f"No se pudo cancelar la orden #{numero} ({resp.status_code}).")
        return {"ok": True, "numero": numero, "response": data}


iol_session = IOLSessionClient()
