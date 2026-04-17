"""
Pizza 4P's Indiranagar — MCP Server
====================================
Wraps the TableCheck Availability v1 + Booking v1 APIs.

Modes:
  - NO_API_KEY  → generates pre-filled TableCheck booking URLs (works immediately)
  - WITH_API_KEY → full Availability + Booking v1 API calls

Set environment variables before running:
  TABLECHECK_SECRET_KEY   your secret_key from TableCheck (optional for URL mode)
  SHOP_SLUG               defaults to "pizza-4ps-in-indiranagar"
"""

import os
import json
import asyncio
from datetime import datetime, timezone
from urllib.parse import urlencode

# --------------------------------------------------------------------------- #
# Graceful import — mcp must be installed: pip install mcp httpx              #
# --------------------------------------------------------------------------- #
try:
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import Tool, TextContent
    import httpx
    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False
    print("⚠  Run:  pip install mcp httpx")

# --------------------------------------------------------------------------- #
# Config                                                                       #
# --------------------------------------------------------------------------- #
SHOP_SLUG   = os.getenv("SHOP_SLUG", "pizza-4ps-in-indiranagar")
SECRET_KEY  = os.getenv("TABLECHECK_SECRET_KEY", "")
BASE_URL    = "https://api.tablecheck.com/api"
BOOKING_URL = f"https://www.tablecheck.com/en/{SHOP_SLUG}/reserve"

HEADERS = {
    "Authorization": SECRET_KEY,
    "Accept":        "application/json",
    "Content-Type":  "application/json",
}

RESTAURANT_INFO = {
    "name":    "Pizza 4P's Indiranagar",
    "address": "No.3275/A, 12th Main Rd, HAL 2nd Stage, Ward 72, Domlur, Bengaluru, Karnataka 560008",
    "phone":   "+91 89 5194 0444",
    "hours":   "Mon–Sun  12:00 PM – 11:30 PM  (Last Order 10:30 PM)",
    "shop_slug": SHOP_SLUG,
    "menu_pdf":  "https://files.pizza4ps.com/countries/india/Pizza-4Ps-INDIA_Food-Menu.pdf",
    "maps_url":  "https://maps.app.goo.gl/UQfVgTJcCmKaHtYj6",
    "booking_url": BOOKING_URL,
}

# --------------------------------------------------------------------------- #
# Helpers                                                                      #
# --------------------------------------------------------------------------- #

def _has_api_key() -> bool:
    return bool(SECRET_KEY and SECRET_KEY.strip())


def _build_booking_url(**params) -> str:
    """Build a pre-filled TableCheck booking page URL."""
    clean = {k: v for k, v in params.items() if v is not None}
    return f"{BOOKING_URL}?{urlencode(clean)}" if clean else BOOKING_URL


async def _tc_get(path: str, params: dict | None = None) -> dict:
    """GET from TableCheck API. Raises on HTTP error."""
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(f"{BASE_URL}{path}", params=params, headers=HEADERS)
        r.raise_for_status()
        return r.json()


async def _tc_post(path: str, body: dict) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(f"{BASE_URL}{path}", json=body, headers=HEADERS)
        r.raise_for_status()
        return r.json()


async def _tc_put(path: str, body: dict) -> dict:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.put(f"{BASE_URL}{path}", json=body, headers=HEADERS)
        r.raise_for_status()
        return r.json()

# --------------------------------------------------------------------------- #
# Tool implementations                                                         #
# --------------------------------------------------------------------------- #

async def tool_restaurant_info(_args: dict) -> str:
    """Return static info about Pizza 4P's Indiranagar."""
    return json.dumps(RESTAURANT_INFO, indent=2)


async def tool_get_booking_url(args: dict) -> str:
    """
    Build a pre-filled TableCheck booking URL.
    Works without an API key — opens TableCheck's form in the browser.
    
    Args:
        date        YYYY-MM-DD
        time        HH:MM  (24-hr, e.g. "19:00")
        pax         party size (integer)
        first_name  (optional)
        last_name   (optional)
        email       (optional)
        phone       (optional)
    """
    date  = args.get("date")
    time  = args.get("time")
    pax   = args.get("pax")

    params: dict = {}
    if pax:
        params["num_people"] = int(pax)
    if date and time:
        # TableCheck URL format: start_at=2026-04-20T19:00:00+05:30
        params["start_at"] = f"{date}T{time}:00+05:30"
    elif date:
        params["start_date"] = date

    for field in ("first_name", "last_name", "email", "phone"):
        if args.get(field):
            params[field] = args[field]

    url = _build_booking_url(**params)
    return json.dumps({
        "booking_url": url,
        "instructions": "Open this URL in a browser to complete the reservation on TableCheck.",
        "mode": "url_redirect",
    }, indent=2)


async def tool_check_availability(args: dict) -> str:
    """
    Check real-time table availability via TableCheck Availability v1 API.
    Requires TABLECHECK_SECRET_KEY environment variable.

    Args:
        date        YYYY-MM-DD  (required)
        time        HH:MM        (required, e.g. "19:00")
        pax         party size   (required)
        days_range  how many days to look ahead (default 1, max 7)
    """
    if not _has_api_key():
        # Graceful fallback: return a booking URL instead
        url = _build_booking_url(
            num_people=args.get("pax"),
            start_at=f"{args['date']}T{args['time']}:00+05:30" if args.get("date") and args.get("time") else None,
        )
        return json.dumps({
            "mode": "url_fallback",
            "message": "No API key configured. Open the booking URL to check availability interactively.",
            "booking_url": url,
        }, indent=2)

    date  = args["date"]
    time_ = args.get("time", "19:00")
    pax   = int(args.get("pax", 2))
    days  = int(args.get("days_range", 1))

    # Calculate date_max
    from datetime import timedelta
    d_min = datetime.strptime(date, "%Y-%m-%d")
    d_max = d_min + timedelta(days=days - 1)

    try:
        data = await _tc_get(
            f"/availability/v1/timetable/{SHOP_SLUG}",
            params={
                "date_min": date,
                "date_max": d_max.strftime("%Y-%m-%d"),
                "time":     time_,
                "pax":      pax,
            },
        )
        return json.dumps(data, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, indent=2)


async def tool_check_calendar(args: dict) -> str:
    """
    Check which dates have availability within a range.
    Requires TABLECHECK_SECRET_KEY.

    Args:
        date_min    YYYY-MM-DD
        date_max    YYYY-MM-DD  (max 3 months from today)
        time        HH:MM  (e.g. "19:00")
        pax         party size
    """
    if not _has_api_key():
        return json.dumps({
            "mode": "url_fallback",
            "message": "No API key configured.",
            "booking_url": BOOKING_URL,
        }, indent=2)

    try:
        data = await _tc_get(
            f"/availability/v1/calendar/{SHOP_SLUG}",
            params={
                "date_min": args["date_min"],
                "date_max": args["date_max"],
                "time":     args.get("time", "19:00"),
                "pax":      int(args.get("pax", 2)),
            },
        )
        return json.dumps(data, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, indent=2)


async def tool_create_blockage(args: dict) -> str:
    """
    Lock a table slot for 5 minutes before confirming a reservation.
    Requires TABLECHECK_SECRET_KEY.

    Args:
        start_at    ISO 8601, e.g. "2026-04-20T19:00:00+05:30"
        pax         party size
    """
    if not _has_api_key():
        return json.dumps({"error": "TABLECHECK_SECRET_KEY not set. This tool requires API access."}, indent=2)

    try:
        data = await _tc_post("/booking/v1/blockages", {
            "shop_id":  SHOP_SLUG,
            "start_at": args["start_at"],
            "pax":      int(args["pax"]),
        })
        return json.dumps(data, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, indent=2)


async def tool_confirm_reservation(args: dict) -> str:
    """
    Finalize a reservation using a Blockage ID.
    Requires TABLECHECK_SECRET_KEY.

    Args:
        blockage_id     from create_blockage
        start_at        ISO 8601
        pax             party size
        first_name      guest first name
        last_name       guest last name
        email           guest email
        phone           guest phone (E.164, e.g. "+918951940444")
        memo            special requests (optional)
    """
    if not _has_api_key():
        return json.dumps({"error": "TABLECHECK_SECRET_KEY not set. This tool requires API access."}, indent=2)

    body = {
        "shop_id":    SHOP_SLUG,
        "blockage_id": args["blockage_id"],
        "start_at":   args["start_at"],
        "pax":        int(args["pax"]),
        "guest": {
            "first_name": args.get("first_name", ""),
            "last_name":  args.get("last_name", ""),
            "email":      args.get("email", ""),
            "phone":      args.get("phone", ""),
        },
    }
    if args.get("memo"):
        body["memo"] = args["memo"]

    try:
        data = await _tc_post("/booking/v1/reservations", body)
        return json.dumps(data, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, indent=2)


async def tool_modify_reservation(args: dict) -> str:
    """
    Amend an existing reservation (time/pax requires a new blockage first).
    Requires TABLECHECK_SECRET_KEY.

    Args:
        reservation_id  ID from confirm_reservation
        blockage_id     required if changing time/pax
        start_at        new time (optional)
        pax             new party size (optional)
        memo            updated special requests (optional)
    """
    if not _has_api_key():
        return json.dumps({"error": "TABLECHECK_SECRET_KEY not set."}, indent=2)

    body: dict = {}
    for field in ("blockage_id", "start_at", "pax", "memo"):
        if args.get(field) is not None:
            body[field] = args[field]
    if "pax" in body:
        body["pax"] = int(body["pax"])

    try:
        data = await _tc_put(f"/booking/v1/reservations/{args['reservation_id']}", body)
        return json.dumps(data, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, indent=2)


async def tool_cancel_reservation(args: dict) -> str:
    """
    Cancel a reservation.
    Requires TABLECHECK_SECRET_KEY.

    Args:
        reservation_id      ID to cancel
        cancel_reason_type  one of: mistake | schedule_change | illness | other
        cancel_reason       free-text reason (optional)
    """
    if not _has_api_key():
        return json.dumps({"error": "TABLECHECK_SECRET_KEY not set."}, indent=2)

    body = {
        "cancel_reason_type": args.get("cancel_reason_type", "other"),
    }
    if args.get("cancel_reason"):
        body["cancel_reason"] = args["cancel_reason"]

    try:
        data = await _tc_put(f"/booking/v1/reservations/{args['reservation_id']}/cancel", body)
        return json.dumps(data, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, indent=2)


async def tool_list_reservations(args: dict) -> str:
    """
    Fetch reservations within a date range.
    Requires TABLECHECK_SECRET_KEY.

    Args:
        date_min    YYYY-MM-DD  (default: today)
        date_max    YYYY-MM-DD  (default: today)
        page        page number (default 1)
    """
    if not _has_api_key():
        return json.dumps({"error": "TABLECHECK_SECRET_KEY not set."}, indent=2)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    date_min = args.get("date_min", today)
    date_max = args.get("date_max", today)

    try:
        data = await _tc_get("/booking/v1/reservations", params={
            "start_at_min": f"{date_min}T00:00:00Z",
            "start_at_max": f"{date_max}T23:59:59Z",
            "page": int(args.get("page", 1)),
        })
        return json.dumps(data, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)}, indent=2)

# --------------------------------------------------------------------------- #
# Tool registry                                                                #
# --------------------------------------------------------------------------- #

TOOLS = [
    Tool(
        name="restaurant_info",
        description=(
            "Get static information about Pizza 4P's Indiranagar: address, "
            "phone, hours, menu PDF link, Google Maps link, and booking URL."
        ),
        inputSchema={"type": "object", "properties": {}},
    ),
    Tool(
        name="get_booking_url",
        description=(
            "Generate a pre-filled TableCheck booking URL for Pizza 4P's Indiranagar. "
            "Works without an API key. Returns a URL the user can open in their browser."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "date":       {"type": "string", "description": "Date in YYYY-MM-DD format"},
                "time":       {"type": "string", "description": "Time in HH:MM 24-hr format, e.g. '19:00'"},
                "pax":        {"type": "integer", "description": "Party size"},
                "first_name": {"type": "string"},
                "last_name":  {"type": "string"},
                "email":      {"type": "string"},
                "phone":      {"type": "string", "description": "E.164 format, e.g. +919876543210"},
            },
        },
    ),
    Tool(
        name="check_availability",
        description=(
            "Check real-time table availability at Pizza 4P's Indiranagar for a given date, "
            "time and party size using the TableCheck Availability API. "
            "Falls back to a booking URL if no API key is configured."
        ),
        inputSchema={
            "type": "object",
            "required": ["date", "pax"],
            "properties": {
                "date":       {"type": "string", "description": "YYYY-MM-DD"},
                "time":       {"type": "string", "description": "HH:MM, e.g. '19:00'"},
                "pax":        {"type": "integer"},
                "days_range": {"type": "integer", "description": "How many days to look ahead (max 7)", "default": 1},
            },
        },
    ),
    Tool(
        name="check_calendar",
        description=(
            "Check which dates have table availability within a date range. "
            "Requires TABLECHECK_SECRET_KEY."
        ),
        inputSchema={
            "type": "object",
            "required": ["date_min", "date_max", "pax"],
            "properties": {
                "date_min": {"type": "string", "description": "YYYY-MM-DD"},
                "date_max": {"type": "string", "description": "YYYY-MM-DD (max 3 months from today)"},
                "time":     {"type": "string", "description": "HH:MM"},
                "pax":      {"type": "integer"},
            },
        },
    ),
    Tool(
        name="create_blockage",
        description=(
            "Lock a table slot for 5 minutes before confirming a reservation. "
            "Must be called before confirm_reservation when time or party size is involved. "
            "Requires TABLECHECK_SECRET_KEY."
        ),
        inputSchema={
            "type": "object",
            "required": ["start_at", "pax"],
            "properties": {
                "start_at": {"type": "string", "description": "ISO 8601, e.g. '2026-04-20T19:00:00+05:30'"},
                "pax":      {"type": "integer"},
            },
        },
    ),
    Tool(
        name="confirm_reservation",
        description=(
            "Finalize a reservation at Pizza 4P's Indiranagar using a Blockage ID. "
            "Call create_blockage first, then this tool. "
            "Requires TABLECHECK_SECRET_KEY."
        ),
        inputSchema={
            "type": "object",
            "required": ["blockage_id", "start_at", "pax", "first_name", "last_name", "email"],
            "properties": {
                "blockage_id": {"type": "string"},
                "start_at":    {"type": "string", "description": "ISO 8601"},
                "pax":         {"type": "integer"},
                "first_name":  {"type": "string"},
                "last_name":   {"type": "string"},
                "email":       {"type": "string"},
                "phone":       {"type": "string", "description": "E.164 format"},
                "memo":        {"type": "string", "description": "Special requests"},
            },
        },
    ),
    Tool(
        name="modify_reservation",
        description=(
            "Amend an existing reservation. If changing time or party size, "
            "create a new blockage first and pass its ID here. "
            "Requires TABLECHECK_SECRET_KEY."
        ),
        inputSchema={
            "type": "object",
            "required": ["reservation_id"],
            "properties": {
                "reservation_id": {"type": "string"},
                "blockage_id":    {"type": "string"},
                "start_at":       {"type": "string"},
                "pax":            {"type": "integer"},
                "memo":           {"type": "string"},
            },
        },
    ),
    Tool(
        name="cancel_reservation",
        description=(
            "Cancel an existing reservation at Pizza 4P's Indiranagar. "
            "Cannot cancel past or already-seated reservations. "
            "Requires TABLECHECK_SECRET_KEY."
        ),
        inputSchema={
            "type": "object",
            "required": ["reservation_id"],
            "properties": {
                "reservation_id":      {"type": "string"},
                "cancel_reason_type":  {
                    "type": "string",
                    "enum": ["mistake", "schedule_change", "illness", "other"],
                    "default": "other",
                },
                "cancel_reason": {"type": "string"},
            },
        },
    ),
    Tool(
        name="list_reservations",
        description=(
            "Fetch a paginated list of reservations at Pizza 4P's Indiranagar "
            "within a date range. Requires TABLECHECK_SECRET_KEY."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "date_min": {"type": "string", "description": "YYYY-MM-DD (default: today)"},
                "date_max": {"type": "string", "description": "YYYY-MM-DD (default: today)"},
                "page":     {"type": "integer", "default": 1},
            },
        },
    ),
]

TOOL_HANDLERS = {
    "restaurant_info":    tool_restaurant_info,
    "get_booking_url":    tool_get_booking_url,
    "check_availability": tool_check_availability,
    "check_calendar":     tool_check_calendar,
    "create_blockage":    tool_create_blockage,
    "confirm_reservation": tool_confirm_reservation,
    "modify_reservation": tool_modify_reservation,
    "cancel_reservation": tool_cancel_reservation,
    "list_reservations":  tool_list_reservations,
}

# --------------------------------------------------------------------------- #
# MCP Server entry-point                                                       #
# --------------------------------------------------------------------------- #

async def main():
    if not MCP_AVAILABLE:
        print("Install dependencies first:  pip install mcp httpx")
        return

    app = Server("pizza4ps-indiranagar")

    @app.list_tools()
    async def list_tools():
        return TOOLS

    @app.call_tool()
    async def call_tool(name: str, arguments: dict):
        handler = TOOL_HANDLERS.get(name)
        if not handler:
            return [TextContent(type="text", text=json.dumps({"error": f"Unknown tool: {name}"}))]
        result = await handler(arguments or {})
        return [TextContent(type="text", text=result)]

    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
