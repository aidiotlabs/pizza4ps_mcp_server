# Pizza 4P's Indiranagar — MCP Server

An MCP server that lets Claude manage table reservations at Pizza 4P's Indiranagar
via the TableCheck API.

---

## Quick Start

### 1. Install dependencies

```bash
pip install mcp httpx
```

### 2. Configure environment variables

**Without API key** (URL mode — works immediately):
```bash
# No setup needed. get_booking_url and restaurant_info work out of the box.
```

**With API key** (full Booking v1 API):
```bash
export TABLECHECK_SECRET_KEY="your_secret_key_from_tablecheck"
export SHOP_SLUG="pizza-4ps-in-indiranagar"   # this is the default, no need to change
```

To get an API key, email **api@tablecheck.com** and request access for the
`pizza-4ps-in-indiranagar` shop. See notes at bottom.

---

### 3. Connect to Claude Desktop

Edit `~/Library/Application Support/Claude/claude_desktop_config.json`
(macOS) or `%APPDATA%\Claude\claude_desktop_config.json` (Windows):

```json
{
  "mcpServers": {
    "pizza4ps": {
      "command": "python",
      "args": ["/absolute/path/to/pizza4ps-mcp/server.py"],
      "env": {
        "TABLECHECK_SECRET_KEY": "your_secret_key_here",
        "SHOP_SLUG": "pizza-4ps-in-indiranagar"
      }
    }
  }
}
```

Restart Claude Desktop. You should see the 🔌 MCP indicator in the UI.

---

### 4. Connect to Claude Code

```bash
claude mcp add pizza4ps python /absolute/path/to/pizza4ps-mcp/server.py
```

Or with env vars:
```bash
TABLECHECK_SECRET_KEY=xxx claude mcp add pizza4ps python /path/to/server.py
```

---

## Tools Available

| Tool | API Key Needed | Description |
|------|---------------|-------------|
| `restaurant_info` | ❌ | Address, hours, phone, menu PDF |
| `get_booking_url` | ❌ | Pre-filled TableCheck booking URL |
| `check_availability` | ✅ (falls back to URL) | Real-time timetable availability |
| `check_calendar` | ✅ | Available dates in a range |
| `create_blockage` | ✅ | Lock a slot for 5 min before confirming |
| `confirm_reservation` | ✅ | Finalize a reservation |
| `modify_reservation` | ✅ | Amend time, pax, or memo |
| `cancel_reservation` | ✅ | Cancel a reservation |
| `list_reservations` | ✅ | List reservations by date range |

---

## Example Conversations with Claude

**Without API key:**
> "Book a table for 2 at Pizza 4P's this Saturday at 7pm"
> → Claude calls `get_booking_url` and returns a pre-filled link.

**With API key:**
> "Is there a table for 4 available at Pizza 4P's on Friday evening?"
> → Claude calls `check_availability` → if yes, `create_blockage` → `confirm_reservation`

> "Cancel my reservation abc123 — change of plans"
> → Claude calls `cancel_reservation`

> "What reservations do we have tomorrow?"
> → Claude calls `list_reservations`

---

## Reservation Workflow (with API key)

```
check_availability  →  create_blockage  →  confirm_reservation
                              ↓
                    (5 min window to confirm)
                              ↓
                   modify_reservation / cancel_reservation
```

---

## Getting API Access

Since Pizza 4P's is not your business, you have two options:

1. **Contact Pizza 4P's directly** — ask them to authorize you as an integration
   partner with TableCheck. They email api@tablecheck.com to approve your shop slug.

2. **Email TableCheck directly** — api@tablecheck.com — explain your use case
   (personal AI assistant / concierge for pizza-4ps-in-indiranagar).

Note: Booking v1 is restricted to 1st-party users and approved integration partners.
The URL-based tools (`restaurant_info`, `get_booking_url`) work for anyone.

---

## Project Structure

```
pizza4ps-mcp/
├── server.py          ← MCP server (all tools)
├── requirements.txt   ← mcp, httpx
└── README.md          ← this file
```
