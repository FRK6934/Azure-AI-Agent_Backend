# Azure AI Agent — Expense Management Assistant

A FastAPI service that exposes an AI agent for natural-language expense management.
The agent runs on **Semantic Kernel** with **Azure OpenAI**, and reaches its expense
tools over the **Model Context Protocol (MCP)** rather than implementing them directly.

Users chat in plain language ("add ₹50 for eggs today, paid by UPI"); the model decides
which tools to call, the MCP server executes them against Supabase, and the agent
replies with the result.

---

## Architecture

```
User → Web Frontend (React)
           │  HTTPS / JSON  (Bearer = Supabase access token)
           ▼
     FastAPI Server  ──── validates token via Supabase Auth
           │
           ▼
  Semantic Kernel Agent (ChatCompletionAgent)
           │
           ├── Azure OpenAI (gpt-4o) — chat completions + function calling
           │
           └── MCP Client (MCPStreamableHttpPlugin)
                     │  MCP protocol over streamable HTTP
                     ▼
               Expense MCP Server (hosted separately)
                     │
                     ▼
               Supabase (PostgreSQL + RLS)
```

**Why MCP:** the expense tools live in a standalone server, so business logic is
decoupled from the AI layer and any MCP-capable client can reuse the same tools.

---

## Tech stack

| Layer | Choice |
|---|---|
| API | FastAPI |
| AI orchestration | Semantic Kernel 1.44+ |
| Model | Azure OpenAI `gpt-4o` (API version `2024-12-01-preview`) |
| Tooling protocol | MCP over streamable HTTP |
| Auth & database | Supabase |
| Runtime | Python 3.13 |
| Package manager | uv |

---

## Project structure

```
azure-ai-agent/
├── pyproject.toml
├── .python-version              # 3.13
├── .env                         # secrets (not committed)
└── src/azure_ai_agent/
    ├── __init__.py
    ├── main.py                  # FastAPI app, auth, /chat endpoint
    └── agent.py                 # Kernel setup, MCP plugin, agent definition
```

---

## Setup

### Prerequisites

- Python 3.13+
- [uv](https://docs.astral.sh/uv/)
- An Azure OpenAI resource with a `gpt-4o` deployment
- A Supabase project
- The Expense MCP server running and reachable

### Install

```bash
uv sync
```

### Environment

Create `.env` in the project root:

```env
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
API_KEY=your-azure-openai-key
PROJECT_ENDPOINT=your-azure-ai-project-endpoint

SUPABASE_URL=https://your-project.supabase.co
SUPABASE_PUBLISHABLE_KEY=your-publishable-key
SUPABASE_SECRET_KEY=your-service-role-key
```

### Run

```bash
uv run uvicorn azure_ai_agent.main:app --reload
```

Serves on `http://localhost:8000`.

---

## API

### `GET /`

Health check.

```json
{ "status": "ok" }
```

### `POST /chat`

Send a message to the agent. Requires a Supabase access token.

**Headers**

```
Authorization: Bearer <supabase_access_token>
Content-Type: application/json
```

**Request**

```json
{ "message": "add transaction of rupees 50 for eggs today, payment mode upi" }
```

**Response**

```json
{
  "response": "The transaction has been successfully added: ...",
  "user_id": "uuid-of-authenticated-user"
}
```

**Errors**

| Status | Cause |
|---|---|
| 401 | Invalid or expired token |
| 500 | Agent, MCP, or database failure |

**Request lifecycle**

1. Extract the bearer token and resolve the user via `supabase.auth.get_user(token)`.
2. Build a per-request agent scoped to that user (`create_agent(user.id)`).
3. The MCP plugin connects, passing the user id as an `X-User-ID` header.
4. The model plans and calls whichever expense tools it needs.
5. The MCP connection is closed and the reply returned.

### CORS

Allowed origins are set in `main.py`:

```
https://azureaiagent.vercel.app
http://localhost:5173
http://localhost:3000
```

---

## The agent

Defined in `agent.py` as a Semantic Kernel `ChatCompletionAgent` named
`ExpenseAssistant`, with the Azure OpenAI service and the MCP plugin registered
on the kernel.

Its instructions enforce three rules:

- Use the expense tools whenever the user asks about real transaction data.
- Never invent transaction information.
- Never assume dates — call the tool without a date range unless the user says
  "today", "this week", "last month", etc.

**User isolation** is header-based: `MCPStreamableHttpPlugin` is constructed with
`headers={"X-User-ID": user_id}`, so the MCP server scopes every query to that user.
The agent is created per request, since the user id is baked into the connection.

A commented-out `MCPStdioPlugin` block remains in the file for running the MCP
server as a local subprocess instead of over HTTP — useful for development.

---

## MCP server functions

Six tools are exposed to the model. All operate only on the authenticated user's data.

### `add_transactions`

Add a new expense transaction. **All fields required.**

| Parameter | Type |
|---|---|
| `transaction_name` | string |
| `date` | string |
| `note` | string |
| `category` | string |
| `amount` | number |
| `receiver_account_name` | string |
| `payment_mode` | string |

### `list_transactions`

List transactions, optionally within a date range.

| Parameter | Type | Default |
|---|---|---|
| `start_date` | string \| null | `null` |
| `end_date` | string \| null | `null` |

### `update_transaction`

Update an existing transaction. **All fields required**, including the id.

| Parameter | Type |
|---|---|
| `transaction_id` | integer |
| `transaction_name` | string |
| `receiver_account_name` | string |
| `date` | string |
| `note` | string |
| `category` | string |
| `amount` | number |
| `payment_mode` | string |

### `delete_transaction`

| Parameter | Type |
|---|---|
| `transaction_id` | integer |

### `get_transaction_summary`

Aggregate spending, optionally within a date range.

| Parameter | Type | Default |
|---|---|---|
| `start_date` | string \| null | `null` |
| `end_date` | string \| null | `null` |

### `get_categories`

No parameters. Returns the valid category taxonomy.

---

## Category taxonomy

`get_categories` returns 20 top-level groups, each with its own subcategories
(every group also has an `other`):

| Group | Example subcategories |
|---|---|
| `food` | groceries, fruits_vegetables, dairy_bakery, dining_out, coffee_tea, snacks, delivery_fees |
| `transport` | fuel, public_transport, cab_ride_hailing, parking, tolls, vehicle_service |
| `housing` | rent, maintenance_hoa, property_tax, repairs_service, cleaning, furnishing |
| `utilities` | electricity, water, gas, internet_broadband, mobile_phone, tv_dth |
| `health` | medicines, doctor_consultation, diagnostics_labs, insurance_health, fitness_gym |
| `education` | books, courses, online_subscriptions, exam_fees, workshops |
| `family_kids` | school_fees, daycare, toys_games, clothes, events_birthdays |
| `entertainment` | movies_events, streaming_subscriptions, games_apps, outing |
| `shopping` | clothing, footwear, accessories, electronics_gadgets, appliances, home_decor |
| `subscriptions` | saas_tools, cloud_ai, newsletters, music_video, storage_backup |
| `personal_care` | salon_spa, grooming, cosmetics, hygiene |
| `gifts_donations` | gifts_personal, charity_donation, festivals |
| `finance_fees` | bank_charges, late_fees, interest, brokerage |
| `business` | software_tools, hosting_domains, marketing_ads, contractor_payments, travel_business, office_supplies |
| `travel` | flights, hotels, train_bus, visa_passport, local_transport, food_travel |
| `home` | household_supplies, cleaning_supplies, kitchenware, small_repairs, pest_control |
| `pet` | food, vet, grooming, supplies |
| `taxes` | income_tax, gst, professional_tax, filing_fees |
| `investments` | mutual_funds, stocks, fd_rd, gold, crypto, brokerage_fees |
| `misc` | uncategorized, rounding |

---

## Supabase schema

Three tables in the `public` schema.

### `transactions`

Written and read by the MCP server.

| Column | Type | Notes |
|---|---|---|
| `id` | bigint | Primary key (tools take an integer `transaction_id`) |
| `user_id` | uuid | Owner → `auth.users` |
| `transaction_name` | text | |
| `receiver_account_name` | text | |
| `date` | date | Transaction date |
| `note` | text | |
| `category` | text | From the taxonomy above |
| `amount` | numeric | |
| `payment_mode` | text | UPI, Cash, Card, … |
| `created_at` | timestamptz | |

### `conversations`

Chat threads, written by the frontend.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | Primary key |
| `user_id` | uuid | Owner → `auth.users` |
| `title` | text | Defaults to "New Conversation" |
| `updated_at` | timestamptz | Drives sidebar ordering |

### `messages`

| Column | Type | Notes |
|---|---|---|
| `id` | uuid | Primary key |
| `conversation_id` | uuid | → `conversations.id` |
| `user_id` | uuid | Owner → `auth.users` |
| `role` | text | `user` or `assistant` |
| `content` | text | Message body |
| `created_at` | timestamptz | Ordering within a thread |

**Row Level Security** should restrict all three tables to `auth.uid() = user_id`.
The frontend uses the publishable key and relies entirely on RLS; the MCP server
scopes queries by the `X-User-ID` header it receives.

---

## Notes and limitations

- **Chat history is not sent to the model.** `/chat` passes only the current
  message, so the agent has no memory of earlier turns. Conversation history is
  stored by the frontend for display purposes only.
- **The agent is rebuilt on every request**, since the MCP connection carries the
  user id. This costs an MCP handshake per message.
- **`X-User-ID` is a trust boundary.** The MCP server must not be publicly reachable
  without its own authentication, or any caller could set that header to another
  user's id. FastAPI verifies the Supabase token before setting it, but the MCP
  server itself does not re-verify.
- **Date handling** is deliberately conservative — the agent omits date filters
  unless the user gives a relative date.
