import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import Marquee from "react-fast-marquee";

const TICKER_QUOTES_EVENT = "hackiol:market-ticker-quotes";
const TICKER_TOGGLE_EVENT = "hackiol:market-ticker-toggle-pause";
const TICKER_STATE_EVENT = "hackiol:market-ticker-state";
const moneyFormat = new Intl.NumberFormat("es-AR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const changeFormat = new Intl.NumberFormat("es-AR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const marketTimeFormat = new Intl.DateTimeFormat("es-AR", {
  timeZone: "America/Argentina/Buenos_Aires",
  day: "2-digit",
  month: "2-digit",
  year: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function formatMarketTime(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "hora no disponible"
    : marketTimeFormat.format(date).replace(",", "");
}

function TickerItem({ instrument, quote, interactive }) {
  const price = Number(quote.price);
  const hasPrice = Number.isFinite(price) && price > 0;
  const priceText = hasPrice
    ? `${moneyFormat.format(price)} ${quote.currency || ""}`.trim()
    : "N/D";
  const dailyChange = Number(quote.change_1d);
  const hasDailyChange =
    quote.daily_change_available === true && Number.isFinite(dailyChange);
  const changeText = hasDailyChange
    ? `${dailyChange > 0 ? "+" : ""}${changeFormat.format(dailyChange)}%`
    : "N/D";
  const changeClass = !hasDailyChange
    ? "unavailable"
    : dailyChange > 0
      ? "up"
      : dailyChange < 0
        ? "down"
        : "flat";
  const marketTime = Number(quote.market_time);
  const marketTimeText =
    Number.isFinite(marketTime) && marketTime > 0
      ? formatMarketTime(marketTime * 1000)
      : "hora no disponible";
  const label = `Abrir análisis de ${instrument.name} (${instrument.symbol}). Precio ${priceText}. Variación diaria ${changeText}. Última cotización reportada: ${marketTimeText}.`;
  const content = (
    <>
      <span className="market-ticker-symbol">{instrument.symbol}</span>
      <span className="market-ticker-name">{instrument.name}</span>
      <span className="market-ticker-price">{priceText}</span>
      <span className={`market-ticker-change ${changeClass}`}>
        <span className="market-ticker-change-period">1D</span> {changeText}
      </span>
    </>
  );

  if (interactive) {
    return (
      <button
        className="market-ticker-item"
        type="button"
        data-market-symbol={instrument.symbol}
        aria-label={label}
      >
        {content}
      </button>
    );
  }
  return (
    <span className="market-ticker-item" data-market-symbol={instrument.symbol}>
      {content}
    </span>
  );
}

function MarketTicker() {
  const [data, setData] = useState(
    window.HACKIOL_MARKET_TICKER_DATA || { instruments: [], quotes: {} },
  );
  const [paused, setPaused] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(
    () => window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [isOverflowing, setIsOverflowing] = useState(false);
  const marqueeRef = useRef(null);

  useEffect(() => {
    const viewport = document.getElementById("market-ticker-window");
    const motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");
    let observedList = null;

    const updateQuotes = (event) => {
      const next = event.detail || {};
      setData({
        instruments: Array.isArray(next.instruments) ? next.instruments : [],
        quotes: next.quotes && typeof next.quotes === "object" ? next.quotes : {},
      });
    };
    const togglePause = () => setPaused((current) => !current);
    const updateReducedMotion = () => setReducedMotion(motionPreference.matches);
    const measureOverflow = () => {
      const list = viewport?.querySelector(".rfm-initial-child-container .market-ticker-group");
      setIsOverflowing(Boolean(list && viewport && list.scrollWidth > viewport.clientWidth + 1));
    };
    const resizeObserver = new ResizeObserver(measureOverflow);
    const mutationObserver = new MutationObserver(() => {
      const list = viewport?.querySelector(".rfm-initial-child-container .market-ticker-group");
      if (list && list !== observedList) {
        if (observedList) resizeObserver.unobserve(observedList);
        observedList = list;
        resizeObserver.observe(list);
      }
      measureOverflow();
    });

    if (viewport) {
      resizeObserver.observe(viewport);
      mutationObserver.observe(viewport, { childList: true, subtree: true });
    }
    window.addEventListener(TICKER_QUOTES_EVENT, updateQuotes);
    window.addEventListener(TICKER_TOGGLE_EVENT, togglePause);
    motionPreference.addEventListener("change", updateReducedMotion);
    measureOverflow();

    return () => {
      window.removeEventListener(TICKER_QUOTES_EVENT, updateQuotes);
      window.removeEventListener(TICKER_TOGGLE_EVENT, togglePause);
      motionPreference.removeEventListener("change", updateReducedMotion);
      resizeObserver.disconnect();
      mutationObserver.disconnect();
    };
  }, []);

  useEffect(() => {
    window.dispatchEvent(
      new CustomEvent(TICKER_STATE_EVENT, {
        detail: { isOverflowing, paused, reducedMotion },
      }),
    );
  }, [isOverflowing, paused, reducedMotion]);

  const instruments = Array.isArray(data.instruments) ? data.instruments : [];
  const quotes = data.quotes || {};

  return (
    <div
      className="market-ticker-marquee-root"
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setPaused(false);
      }}
    >
      <div className="market-ticker-visual" aria-hidden="true">
        <Marquee
          ref={marqueeRef}
          className="market-ticker-marquee"
          speed={15}
          play={isOverflowing && !paused && !reducedMotion}
          pauseOnHover
        >
          <ul className="market-ticker-group">
            {instruments.map((instrument) => (
              <li key={instrument.symbol}>
                <TickerItem
                  instrument={instrument}
                  quote={quotes[instrument.symbol] || {}}
                  interactive={false}
                />
              </li>
            ))}
          </ul>
        </Marquee>
      </div>
      <ul
        className="market-ticker-group market-ticker-accessible"
        aria-label="Acciones y rendimiento diario"
      >
        {instruments.map((instrument) => (
          <li key={instrument.symbol}>
            <TickerItem
              instrument={instrument}
              quote={quotes[instrument.symbol] || {}}
              interactive
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

const rootElement = document.getElementById("market-ticker-react-root");
if (rootElement) createRoot(rootElement).render(<MarketTicker />);
