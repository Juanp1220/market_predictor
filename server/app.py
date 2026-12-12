"""HTTP API for the phone app (Starlette, served by uvicorn)."""

from __future__ import annotations

import contextlib
import logging
import os
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .alerts import AlertChecker
from .services import MarketService, NBAService
from .sports_service import SportsService

log = logging.getLogger("predictor.server")


def create_app(market: MarketService | None = None, nba: NBAService | None = None,
               sports: SportsService | None = None, alert_interval: float | None = 600) -> Starlette:
    data_dir = Path(os.environ.get("PREDICTOR_DATA", "data"))
    market = market or MarketService(data_dir)
    nba = nba or NBAService(data_dir)
    sports = sports or SportsService(data_dir)

    def endpoint(fn):
        """Run blocking work in a thread and turn errors into JSON."""
        async def wrapper(request: Request):
            try:
                body = {}
                if request.method in ("POST", "PUT"):
                    raw = await request.body()
                    body = await request.json() if raw else {}
                result = await run_in_threadpool(fn, request, body)
                return JSONResponse(result)
            except ValueError as exc:
                return JSONResponse({"error": str(exc)}, status_code=400)
            except ImportError as exc:
                msg = str(exc) if "pip install" in str(exc) else f"{exc}. Run: pip install -r requirements.txt"
                return JSONResponse({"error": msg}, status_code=500)
            except Exception as exc:  # pragma: no cover
                log.exception("Request failed")
                return JSONResponse({"error": f"{type(exc).__name__}: {exc}"}, status_code=500)
        return wrapper

    p = lambda r, k: r.path_params[k]  # noqa: E731
    q = lambda r, k, d=None: r.query_params.get(k, d)  # noqa: E731

    routes = [
        Route("/api/health", endpoint(lambda r, b: {"ok": True})),
        Route("/api/search", endpoint(lambda r, b: {"results": market.search(q(r, "q", ""))})),
        Route("/api/signal/{symbol}", endpoint(lambda r, b: market.signal(p(r, "symbol"), q(r, "model")))),
        Route("/api/backtest/{symbol}", endpoint(lambda r, b: market.backtest(p(r, "symbol"), q(r, "model")))),
        Route("/api/watchlist", endpoint(lambda r, b: {"items": market.watchlist_signals()})),
        Route("/api/watchlist", endpoint(lambda r, b: {"symbols": market.add_to_watchlist(b.get("symbol", ""))}),
              methods=["POST"]),
        Route("/api/watchlist/{symbol}",
              endpoint(lambda r, b: {"symbols": market.remove_from_watchlist(p(r, "symbol"))}), methods=["DELETE"]),
        Route("/api/news/{symbol}", endpoint(lambda r, b: market.news(p(r, "symbol")))),
        Route("/api/alerts", endpoint(lambda r, b: market.alerts_view(int(q(r, "since", 0) or 0)))),
        Route("/api/alerts", endpoint(lambda r, b: market.set_alert(
            b.get("symbol", ""), b.get("move_pct"), b.get("signal", True))), methods=["POST"]),
        Route("/api/alerts/check", endpoint(lambda r, b: market.check_alerts()), methods=["POST"]),
        Route("/api/alerts/clear", endpoint(
            lambda r, b: (market.alerts.clear_events(), market.alerts_view())[1]), methods=["POST"]),
        Route("/api/alerts/{symbol}", endpoint(lambda r, b: market.remove_alert(p(r, "symbol"))),
              methods=["DELETE"]),
        Route("/api/holdings", endpoint(lambda r, b: market.holdings_summary())),
        Route("/api/holdings", endpoint(lambda r, b: market.set_holding(
            b.get("symbol", ""), b.get("shares"), b.get("avg_cost"))), methods=["POST"]),
        Route("/api/holdings/{symbol}", endpoint(lambda r, b: market.remove_holding(p(r, "symbol"))),
              methods=["DELETE"]),
        Route("/api/portfolio", endpoint(lambda r, b: market.portfolio_summary())),
        Route("/api/portfolio/buy", endpoint(
            lambda r, b: market.paper_buy(b.get("symbol", ""), float(b.get("amount", 0)))), methods=["POST"]),
        Route("/api/portfolio/sell", endpoint(lambda r, b: market.paper_sell(b.get("symbol", ""))),
              methods=["POST"]),
        Route("/api/portfolio/auto", endpoint(lambda r, b: market.paper_auto()), methods=["POST"]),
        Route("/api/portfolio/reset", endpoint(
            lambda r, b: (market.portfolio.reset(float(b.get("cash", 10_000))), market.portfolio_summary())[1]),
            methods=["POST"]),
        Route("/api/nba/today", endpoint(lambda r, b: nba.today())),
        Route("/api/nba/predict", endpoint(lambda r, b: nba.matchup(q(r, "home", ""), q(r, "away", "")))),
        Route("/api/nba/line", endpoint(lambda r, b: nba.line(float(q(r, "prob")), float(q(r, "odds"))))),
        Route("/api/nba/info", endpoint(lambda r, b: nba.info())),
        Route("/api/sports", endpoint(lambda r, b: sports.catalog())),
        Route("/api/sports/line", endpoint(lambda r, b: sports.line(float(q(r, "prob")), float(q(r, "odds"))))),
        Route("/api/sports/{league}", endpoint(lambda r, b: sports.overview(p(r, "league")))),
        Route("/api/sports/{league}/predict", endpoint(lambda r, b: sports.matchup(
            p(r, "league"), q(r, "home", ""), q(r, "away", ""), q(r, "neutral", "") in ("1", "true")))),
    ]
    middleware = [Middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])]

    @contextlib.asynccontextmanager
    async def lifespan(app):
        checker = None
        if alert_interval:
            checker = AlertChecker(market.alerts, market.signal, alert_interval)
            checker.start()
        yield
        if checker:
            checker.stop()

    return Starlette(routes=routes, middleware=middleware, lifespan=lifespan)
