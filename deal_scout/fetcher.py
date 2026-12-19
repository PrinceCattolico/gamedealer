from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

from .config import get_api_base

USER_AGENT = "PCGameDealScout/1.0 (+https://github.com/public-python-sql-tools)"


def _get_json(url: str, timeout: int = 15) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = resp.read().decode("utf-8")
    return json.loads(payload)


def fetch_stores(api_base: str | None = None) -> list[dict[str, Any]]:
    base = (api_base or get_api_base()).rstrip("/")
    raw = _get_json(f"{base}/stores")
    stores = []
    for item in raw:
        stores.append({
            "store_id": str(item.get("storeID", "")),
            "store_name": str(item.get("storeName", "Unknown Store")),
            "is_active": int(item.get("isActive", 1)),
        })
    return stores


def fetch_deals(
    *,
    limit: int = 40,
    max_price: float | None = 30.0,
    min_steam_rating: int = 70,
    title: str | None = None,
    sort_by: str = "Deal Rating",
    api_base: str | None = None,
) -> list[dict[str, Any]]:
    base = (api_base or get_api_base()).rstrip("/")
    params: dict[str, Any] = {
        "pageSize": max(1, min(limit, 60)),
        "sortBy": sort_by,
        "onSale": 1,
    }
    if max_price is not None:
        params["upperPrice"] = f"{max_price:.2f}"
    if min_steam_rating > 0:
        params["steamRating"] = min_steam_rating
    if title:
        params["title"] = title

    query = urllib.parse.urlencode(params)
    raw = _get_json(f"{base}/deals?{query}")

    deals: list[dict[str, Any]] = []
    for item in raw:
        try:
            sale_price = float(item.get("salePrice", 0.0))
            normal_price = float(item.get("normalPrice", sale_price))
            savings_pct = float(item.get("savings", 0.0))
            deal_rating = float(item.get("dealRating", 0.0))
        except (TypeError, ValueError):
            continue

        metacritic_raw = item.get("metacriticScore")
        steam_raw = item.get("steamRatingPercent")
        deals.append({
            "game_id": str(item.get("gameID", "")),
            "title": str(item.get("title", "Untitled Game")),
            "store_id": str(item.get("storeID", "1")),
            "deal_id": str(item.get("dealID", "")),
            "sale_price": sale_price,
            "normal_price": normal_price,
            "savings_pct": savings_pct,
            "deal_rating": deal_rating,
            "steam_app_id": item.get("steamAppID") or None,
            "metacritic_score": int(metacritic_raw) if str(metacritic_raw).isdigit() and int(metacritic_raw) > 0 else None,
            "steam_rating_pct": int(steam_raw) if str(steam_raw).isdigit() and int(steam_raw) > 0 else None,
            "thumb_url": item.get("thumb") or None,
        })
    return deals
