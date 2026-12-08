import "jsr:@supabase/functions-js/edge-runtime.d.ts";

const CORS_HEADERS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
};

const TICKER_RE = /^[1-9]\d{3}$/;
const CACHE_TTL_MS = 12_000;

interface LiveQuote {
  ticker: string;
  price: number;
  prevClose: number;
  change: number;
  changePct: number;
  sparkline: number[];
  marketTime: number | null;
  source: "twse" | "yahoo";
}

interface CacheEntry {
  expiresAt: number;
  data: LiveQuote;
}

const quoteCache = new Map<string, CacheEntry>();

async function fetchTwseRealtime(
  tickers: string[]
): Promise<Map<string, { price: number; prevClose: number }>> {
  const out = new Map<string, { price: number; prevClose: number }>();
  if (tickers.length === 0) return out;

  try {
    const exCh = tickers.map((t) => `tse_${t}.tw`).join("|");
    const url = `https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=${encodeURIComponent(
      exCh
    )}&json=1&delay=0`;
    const resp = await fetch(url, {
      headers: {
        "User-Agent": "Mozilla/5.0 (compatible; tw-stock-radar/1.0)",
        Referer: "https://mis.twse.com.tw/stock/fibest.jsp",
      },
      signal: AbortSignal.timeout(4500),
    });
    if (!resp.ok) return out;
    const json = await resp.json();
    const arr = Array.isArray(json?.msgArray) ? json.msgArray : [];
    for (const item of arr) {
      const code = String(item?.c ?? "").trim();
      const zRaw = String(item?.z ?? "").trim();
      const yRaw = String(item?.y ?? "").trim();
      const z = Number.parseFloat(zRaw);
      const y = Number.parseFloat(yRaw);
      if (TICKER_RE.test(code) && Number.isFinite(z) && z > 0 && Number.isFinite(y) && y > 0) {
        out.set(code, { price: z, prevClose: y });
      }
    }
  } catch {
    // Graceful fallback to Yahoo Finance if TWSE MIS is slow or unavailable
  }
  return out;
}

async function fetchYahooChart(
  ticker: string,
  range: "1d" | "5d",
  interval: "5m" | "30m"
): Promise<{
  price: number | null;
  prevClose: number | null;
  sparkline: number[];
  marketTime: number | null;
}> {
  const url = `https://query1.finance.yahoo.com/v8/finance/chart/${ticker}.TW?range=${range}&interval=${interval}`;
  try {
    const resp = await fetch(url, {
      headers: {
        "User-Agent":
          "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
      },
      signal: AbortSignal.timeout(5500),
    });
    if (!resp.ok) {
      return { price: null, prevClose: null, sparkline: [], marketTime: null };
    }
    const payload = await resp.json();
    const res = payload?.chart?.result?.[0];
    if (!res) {
      return { price: null, prevClose: null, sparkline: [], marketTime: null };
    }
    const meta = res.meta ?? {};
    const closesRaw: unknown[] = res.indicators?.quote?.[0]?.close ?? [];
    const closes = closesRaw
      .filter((v): v is number => typeof v === "number" && Number.isFinite(v) && v > 0)
      .map((v) => Math.round(v * 100) / 100);

    const price =
      typeof meta.regularMarketPrice === "number" && meta.regularMarketPrice > 0
        ? meta.regularMarketPrice
        : closes.length > 0
        ? closes[closes.length - 1]
        : null;

    const prevClose =
      typeof meta.chartPreviousClose === "number" && meta.chartPreviousClose > 0
        ? meta.chartPreviousClose
        : typeof meta.previousClose === "number" && meta.previousClose > 0
        ? meta.previousClose
        : closes.length > 0
        ? closes[0]
        : null;

    const marketTime =
      typeof meta.regularMarketTime === "number" ? meta.regularMarketTime : null;

    return { price, prevClose, sparkline: closes, marketTime };
  } catch {
    return { price: null, prevClose: null, sparkline: [], marketTime: null };
  }
}

function downsample(values: number[], maxPoints = 36): number[] {
  if (values.length <= maxPoints) return values;
  const out: number[] = [];
  const step = (values.length - 1) / (maxPoints - 1);
  for (let i = 0; i < maxPoints; i++) {
    out.push(values[Math.round(i * step)]);
  }
  return out;
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: CORS_HEADERS });
  }

  try {
    const url = new URL(req.url);
    let rawTickers = url.searchParams.get("tickers") ?? "";
    if (!rawTickers && req.method === "POST") {
      try {
        const body = await req.json();
        if (Array.isArray(body?.tickers)) {
          rawTickers = body.tickers.join(",");
        } else if (typeof body?.tickers === "string") {
          rawTickers = body.tickers;
        }
      } catch {
        // ignore invalid JSON
      }
    }

    const tickers = Array.from(
      new Set(
        rawTickers
          .split(",")
          .map((t) => t.trim())
          .filter((t) => TICKER_RE.test(t))
      )
    ).slice(0, 25);

    if (tickers.length === 0) {
      return new Response(
        JSON.stringify({ quotes: {}, fetchedAt: new Date().toISOString() }),
        {
          status: 200,
          headers: { ...CORS_HEADERS, "Content-Type": "application/json" },
        }
      );
    }

    const now = Date.now();
    const result: Record<string, LiveQuote> = {};
    const toFetch: string[] = [];

    for (const t of tickers) {
      const cached = quoteCache.get(t);
      if (cached && cached.expiresAt > now) {
        result[t] = cached.data;
      } else {
        toFetch.push(t);
      }
    }

    if (toFetch.length > 0) {
      const [twseMap, yahooList] = await Promise.all([
        fetchTwseRealtime(toFetch),
        Promise.all(
          toFetch.map(async (ticker) => {
            let chart = await fetchYahooChart(ticker, "1d", "5m");
            if (chart.sparkline.length < 4) {
              const fallback = await fetchYahooChart(ticker, "5d", "30m");
              if (fallback.sparkline.length > chart.sparkline.length) {
                chart = {
                  price: chart.price ?? fallback.price,
                  prevClose: chart.prevClose ?? fallback.prevClose,
                  sparkline: fallback.sparkline,
                  marketTime: chart.marketTime ?? fallback.marketTime,
                };
              }
            }
            return { ticker, chart };
          })
        ),
      ]);

      for (const { ticker, chart } of yahooList) {
        const twse = twseMap.get(ticker);
        const price = twse?.price ?? chart.price;
        const prevClose = twse?.prevClose ?? chart.prevClose;
        if (!price || !prevClose) continue;

        const change = Math.round((price - prevClose) * 100) / 100;
        const changePct = Math.round(((price - prevClose) / prevClose) * 10000) / 100;

        let sparkline = downsample(chart.sparkline, 36);
        if (twse && sparkline.length > 0 && sparkline[sparkline.length - 1] !== twse.price) {
          sparkline = [...sparkline.slice(0, 35), twse.price];
        }

        const item: LiveQuote = {
          ticker,
          price,
          prevClose,
          change,
          changePct,
          sparkline,
          marketTime: chart.marketTime,
          source: twse ? "twse" : "yahoo",
        };
        result[ticker] = item;
        quoteCache.set(ticker, { expiresAt: now + CACHE_TTL_MS, data: item });
      }
    }

    return new Response(
      JSON.stringify({
        quotes: result,
        fetchedAt: new Date().toISOString(),
      }),
      {
        status: 200,
        headers: {
          ...CORS_HEADERS,
          "Content-Type": "application/json",
          "Cache-Control": "public, max-age=10",
        },
      }
    );
  } catch (err) {
    return new Response(
      JSON.stringify({ error: String(err) }),
      {
        status: 500,
        headers: { ...CORS_HEADERS, "Content-Type": "application/json" },
      }
    );
  }
});
