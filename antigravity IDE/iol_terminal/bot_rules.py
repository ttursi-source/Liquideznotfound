"""Reglas de compra y venta del bot, compartidas por la CLI y la web."""

BUY = ("Compra", "Compra Fuerte")
MAX_SPREAD = 0.01
MIN_UPSIDE = {"bajo": 3, "medio": 10, "alto": 3}

RULES = [
    "COMPRA: el activo está en la cartera óptima, el consenso es Compra o Compra Fuerte y el upside supera el "
    "mínimo del perfil. Se entra en 3 tramos (día 0, +30 y +60) con límite en la punta vendedora; no se compra "
    "si el spread supera 1%.",
    "VENTA 1, tesis cumplida: el precio llega al objetivo de los analistas; se vende hasta volver al peso objetivo.",
    "VENTA 2, tesis rota: consenso Mantener o Venta, o upside menor a 3%, en 2 revisiones mensuales seguidas.",
    "VENTA 3, stop de largo plazo: caída desde la entrada de 15% (bajo), 25% (medio) o 35% (alto) Y precio bajo "
    "la media de 200 ruedas.",
    "REBALANCEO: revisión trimestral si un peso se aleja más de 5 puntos del objetivo.",
    "Se revisa una vez al mes, nunca intradía. Tenencia mínima 30 días (salvo stop): ida y vuelta cuesta ~1% "
    "en comisiones.",
]


def buy_signal(price, spread, target, consensus, min_upside):
    """(acción, motivo) para entrar hoy en una posición del plan."""
    upside = (target / price - 1) * 100
    if consensus not in BUY:
        return "NO COMPRAR", f"consenso actual: {consensus}"
    if upside < min_upside:
        return "NO COMPRAR", f"upside {upside:.0f}% menor al mínimo"
    if spread is not None and spread > MAX_SPREAD:
        return "ESPERAR", f"spread {spread:.1%}"
    return "COMPRAR 1er tramo", f"upside {upside:.0f}% y consenso {consensus}"


def sell_signal(price, entry, target, sma200, consensus, upside, strikes, days_held, stop):
    """(acción, motivo, strikes) para una posición, según las reglas de venta."""
    broken = consensus not in BUY or (upside is not None and upside < 3)
    strikes = strikes + 1 if broken else 0
    if price <= entry * (1 - stop) and sma200 is not None and price < sma200:
        return "VENDER TODO", f"stop de largo plazo ({price / entry - 1:.0%} y bajo SMA200)", strikes
    if days_held < 30:
        return "MANTENER", "tenencia mínima de 30 días", strikes
    if target and price >= target:
        return "RECORTAR", "llegó al precio objetivo", strikes
    if strikes >= 2:
        return "VENDER TODO", "tesis rota en 2 revisiones", strikes
    return "MANTENER", "tesis vigente", strikes
