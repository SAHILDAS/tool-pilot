"""Approved tool definitions and deterministic validation."""

import ast
import math
import operator
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field

from .store import encode, identifier

Short = Annotated[str, Field(min_length=1, max_length=120)]
Priority = Literal["low", "medium", "high"]


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Calculation(Arguments):
    expression: Annotated[str, Field(min_length=1, max_length=120)]


class Clock(Arguments):
    timezone: Short = "UTC"


class Filters(Arguments):
    keywords: Short | None = None
    category: Short | None = None
    limit: Annotated[int, Field(ge=1, le=25)] = 10
    offset: Annotated[int, Field(ge=0, le=1000)] = 0


class TaskFilters(Filters):
    status: Literal["pending", "completed"] | None = None
    priority: Priority | None = None
    from_date: date | None = None
    to_date: date | None = None


class TaskId(Arguments):
    task_id: Short


class NewTask(Arguments):
    title: Short
    description: Annotated[str, Field(max_length=1000)] = ""
    priority: Priority = "medium"
    due_date: date | None = None
    minutes: Annotated[int, Field(ge=1, le=10080)] = 60


class ProductFilters(Filters):
    minimum_price_minor: Annotated[int, Field(ge=0)] | None = None
    maximum_price_minor: Annotated[int, Field(ge=0)] | None = None
    available: bool | None = None


def calculate(expression):
    operations = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
    }
    tree = ast.parse(expression.strip(), mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 32:
        raise ValueError("Expression is too complex")

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = node.value
        elif isinstance(node, ast.BinOp) and type(node.op) in operations:
            value = operations[type(node.op)](visit(node.left), visit(node.right))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        else:
            raise ValueError("Use numeric literals and +, -, *, or /")
        if abs(value) > 1e12 or not math.isfinite(value):
            raise ValueError("Number exceeds calculator limits")
        return value

    return {"value": visit(tree.body)}


def current_time(timezone):
    try:
        return {"datetime": datetime.now(ZoneInfo(timezone)).isoformat(), "timezone": timezone}
    except ZoneInfoNotFoundError as error:
        raise ValueError("Unknown timezone") from error


def select(store, table, filters, columns):
    clauses, args = [], []
    for field, operation, value in filters:
        if value is not None:
            clauses.append(f"{field} {operation} ?")
            args.append(value)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return {
        "items": store.rows(
            f"SELECT {columns} FROM {table}{where} ORDER BY id LIMIT ? OFFSET ?",
            (*args, filters.limit, filters.offset),
        )
    }


@dataclass
class Query:
    predicates: list
    limit: int
    offset: int

    def __iter__(self):
        return iter(self.predicates)


def search_tasks(store, a):
    predicates = [(name, "=", a.get(name)) for name in ("status", "priority", "category")]
    predicates += [
        ("due_date", ">=", a.get("from_date")),
        ("due_date", "<=", a.get("to_date")),
        ("title", "LIKE", f"%{a['keywords']}%" if a.get("keywords") else None),
    ]
    if a.get("from_date") and a.get("to_date") and a["from_date"] > a["to_date"]:
        raise ValueError("Invalid date range")
    return select(
        store,
        "tasks",
        Query(predicates, a["limit"], a["offset"]),
        "id,title,description,status,priority,category,due_date,minutes",
    )


def search_products(store, a):
    lower, upper = a.get("minimum_price_minor"), a.get("maximum_price_minor")
    if lower is not None and upper is not None and lower > upper:
        raise ValueError("Invalid price range")
    predicates = [
        ("category", "=", a.get("category")),
        ("available", "=", a.get("available")),
        ("price_minor", ">=", lower),
        ("price_minor", "<=", upper),
        ("name", "LIKE", f"%{a['keywords']}%" if a.get("keywords") else None),
    ]
    return select(store, "products", Query(predicates, a["limit"], a["offset"]), "*")


def get_task(store, a):
    row = store.one(
        "SELECT id,title,description,status,priority,category,due_date,minutes FROM tasks WHERE id=?",
        (a["task_id"],),
    )
    if row is None:
        raise LookupError("Task not found")
    return row


def create_task(connection, args, operation_key):
    task_id = identifier()
    connection.exec_driver_sql(
        "INSERT INTO tasks VALUES (?,?,?,'pending',?,'general',?,?,?)",
        (
            task_id,
            args["title"],
            args["description"],
            args["priority"],
            args["due_date"],
            args["minutes"],
            operation_key,
        ),
    )
    return {"task_id": task_id, "title": args["title"]}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    model: type[Arguments] | None = None
    handler: object = None
    effect: str = "read"
    version: str = "1"
    schema: dict | None = None
    category: str = "local"
    timeout: float = 10
    retries: int = 2

    @property
    def id(self):
        prefix = "mcp.toolpilot" if self.category == "mcp" else "local"
        return f"{prefix}.{self.name}"

    @property
    def alias(self):
        return self.name if self.category == "local" else f"mcp_toolpilot_{self.name}"

    def metadata(self):
        return {
            "id": self.id,
            "name": self.name,
            "display_name": self.name.replace("_", " ").title(),
            "description": self.description,
            "effect": self.effect,
            "version": self.version,
            "category": self.category,
            "timeout": self.timeout,
            "retries": self.retries if self.effect == "read" else 0,
            "scope": "synthetic_local_data",
            "requires_approval": self.effect == "write",
            "parameters": self.schema
            if self.schema is not None
            else self.model.model_json_schema(),
        }

    def validate(self, args):
        if not isinstance(args, dict) or len(encode(args)) > 8192:
            raise ValueError("Invalid arguments")
        if self.model is not None:
            return self.model.model_validate_json(encode(args)).model_dump(mode="json")
        from jsonschema import Draft202012Validator

        Draft202012Validator(self.schema).validate(args)
        return args


BUILTINS = (
    Tool(
        "calculate",
        "Compute arithmetic, e.g. 25/100*800 for 25% of 800.",
        Calculation,
        lambda _, a: calculate(a["expression"]),
    ),
    Tool(
        "get_current_datetime",
        "Get the runtime date and time in an IANA timezone.",
        Clock,
        lambda _, a: current_time(a["timezone"]),
    ),
    Tool(
        "search_tasks",
        "Search synthetic tasks by status, priority, or other filters.",
        TaskFilters,
        search_tasks,
    ),
    Tool("get_task", "Retrieve a synthetic task by its ID.", TaskId, get_task),
    Tool(
        "create_task",
        "Propose creating a synthetic task. Requires a human decision.",
        NewTask,
        create_task,
        effect="write",
    ),
    Tool(
        "search_products",
        "Search products. Prices are integer paise.",
        ProductFilters,
        search_products,
    ),
)
