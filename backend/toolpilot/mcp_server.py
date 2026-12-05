"""Bundled read-only MCP server. Stdout is reserved for protocol messages."""

from typing import TypedDict

from mcp.server.fastmcp import FastMCP

from .store import Store
from .tools import Clock, ProductFilters, current_time, search_products

server = FastMCP("ToolPilot Local Tools")


class TimeResult(TypedDict):
    datetime: str
    timezone: str


class Product(TypedDict):
    id: str
    name: str
    category: str
    price_minor: int
    available: int


class ProductResult(TypedDict):
    items: list[Product]


@server.tool(structured_output=True)
def get_current_datetime(timezone: str = "UTC") -> TimeResult:
    """Get the current time in an IANA timezone."""
    return current_time(Clock(timezone=timezone).timezone)


@server.tool(structured_output=True)
def find_products(
    keywords: str | None = None,
    category: str | None = None,
    minimum_price_minor: int | None = None,
    maximum_price_minor: int | None = None,
    available: bool | None = None,
    limit: int = 10,
    offset: int = 0,
) -> ProductResult:
    """Search synthetic products with prices in integer paise."""
    args = ProductFilters(
        keywords=keywords,
        category=category,
        minimum_price_minor=minimum_price_minor,
        maximum_price_minor=maximum_price_minor,
        available=available,
        limit=limit,
        offset=offset,
    )
    store = Store()
    try:
        return search_products(store, args.model_dump())
    finally:
        store.engine.dispose()


if __name__ == "__main__":
    server.run(transport="stdio")
