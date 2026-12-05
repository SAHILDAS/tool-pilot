"""Client for the single bundled server. Commands and capabilities are locally defined."""

import asyncio
import sys
from contextlib import asynccontextmanager

from jsonschema import Draft202012Validator
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .tools import Clock, ProductFilters, Tool

CATALOG = {
    "get_current_datetime": ("get_current_datetime", Clock, "Get the current time."),
    "find_products": ("search_products", ProductFilters, "Find synthetic products by price."),
}


@asynccontextmanager
async def connection(store):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "toolpilot.mcp_server"],
        env={"TOOLPILOT_DATA_DIR": str(store.checkpoint.parent)},
    )
    async with (
        stdio_client(params) as (reader, writer),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        yield session


def checked_schema(name, schema):
    _, model, _ = CATALOG[name]
    Draft202012Validator.check_schema(schema)
    local = model.model_json_schema()
    if (
        schema.get("type") != "object"
        or set(schema.get("properties", {})) != set(local["properties"])
        or set(schema.get("required", [])) != set(local.get("required", []))
    ):
        raise ValueError("Discovered schema does not match the approved catalog")

    def types(property_schema):
        return {variant.get("type") for variant in property_schema.get("anyOf", [property_schema])}

    if any(
        types(schema["properties"][key]) != types(value)
        for key, value in local["properties"].items()
    ):
        raise ValueError("Discovered argument types do not match the approved catalog")
    return local


async def discover(store):
    async with asyncio.timeout(10), connection(store) as session:
        tools = []
        for item in (await session.list_tools()).tools:
            if item.name not in CATALOG:
                continue
            name, model, description = CATALOG[item.name]
            schema = checked_schema(item.name, item.inputSchema)
            tools.append(
                Tool(
                    name, description, model=model, handler=item.name, schema=schema, category="mcp"
                )
            )
        if len(tools) != len(CATALOG) or len({tool.id for tool in tools}) != len(CATALOG):
            raise ValueError("Incomplete or duplicate MCP tool catalog")
        return tools


async def invoke(store, tool, args):
    async with connection(store) as session:
        result = await session.call_tool(tool.handler, args)
        if result.isError:
            raise ValueError("MCP tool returned an error")
        if result.structuredContent is None:
            raise ValueError("MCP tool returned no structured result")
        return result.structuredContent
