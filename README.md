# AI DevSecOps Security Assistant

A FastAPI-based AI-powered security assistant that uses LLM tool-calling to help with DevSecOps tasks. The assistant can analyze security scan results, lookup CVE information, and create security tickets.

## Project Overview

This project demonstrates an LLM with dynamic tool-calling capabilities integrated with a React frontend. Users can ask security-related questions, and the AI assistant will decide which tools to invoke to provide the best response.

### Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Frontend (React)                          │
│  - Chat UI with multi-turn conversation support                 │
│  - Real-time streaming response display                         │
│  - Per-message feedback (thumbs up/down)                        │
│  - Displays tool-call traces (optional via /api/ai-assistant/json) │
└────────────────────────┬────────────────────────────────────────┘
                         │ HTTP/WebSocket
                         │
┌────────────────────────▼────────────────────────────────────────┐
│                     Backend (FastAPI)                            │
│  Endpoints:                                                      │
│  - POST /api/ai-assistant          (streaming response)         │
│  - POST /api/ai-assistant/json     (structured JSON + tool calls)│
│  - POST /api/feedback              (store user feedback)        │
└────────────────────────┬────────────────────────────────────────┘
                         │
          ┌──────────────┼──────────────┐
          │              │              │
    ┌─────▼─────┐  ┌────▼─────┐  ┌────▼──────┐
    │   Agent   │  │   Tools  │  │ Data Store│
    │(LangChain)│  │(with     │  │           │
    │           │  │ logging) │  │ - tickets.db
    │ GPT-4o-   │  │          │  │ - cve_data.txt
    │ mini      │  │ 1. get_  │  │ - cve_data.json
    │           │  │    scan_ │  │ - scan_results.json
    │           │  │    results│  │ - feedback.jsonl
    │           │  │ 2. get_cve│  └───────────┘
    │           │  │    _info  │
    │           │  │ 3. create │
    │           │  │    _ticket│
    └───────────┘  └──────────┘
```

---

## Features

### 1. **LLM Tool-Calling**
The assistant uses OpenAI's GPT-4o-mini with function-calling to decide which tools to invoke:
- **get_scan_results(project_id)** — Retrieves SAST/DAST scan results from `scan_results.json`
- **get_cve_info(cve_id)** — Looks up CVE details from `cve_data.txt` (human-readable text format)
- **create_ticket(severity, desc)** — Creates security tickets in SQLite database

### 2. **Streaming Responses**
- Real-time incremental response streaming from backend to frontend
- Partial updates displayed as the assistant responds
- Smooth UX without waiting for full response

### 3. **Multi-Turn Conversation**
- Maintains conversation history (last ~10 messages / ~5 turns)
- Context-aware responses with trimmed history to reduce token usage
- Per-message feedback collection

### 4. **Tool-Call Logging**
- Every tool invocation is logged with input and output
- Per-request call log using Python ContextVar
- Available via `/api/ai-assistant/json` endpoint

### 5. **Feedback Persistence**
- User feedback (thumbs up/down) stored per-message
- NDJSON format (`feedback.jsonl`) for simple, line-delimited records
- Includes timestamp, user info, question, and response

---

## Setup & Installation

### Prerequisites
- Python 3.11+
- Node.js 16+ (for frontend)
- OpenAI API key

### Backend Setup

1. **Install Python dependencies:**
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**
   Create a `.env` file in the `backend/` directory:
   ```
   OPENAI_API_KEY=your-api-key-here
   AUTH0_DOMAIN=your-auth0-domain
   AUTH0_CLIENT_ID=your-auth0-client-id
   ```

3. **Run the backend:**
   ```bash
   cd backend
   uvicorn main:app --reload
   ```
   Backend runs on `http://localhost:8000`

### Frontend Setup

1. **Install Node dependencies:**
   ```bash
   cd frontend
   npm install
   ```

2. **Configure Auth0 (if not already configured):**
   - Update `frontend/src/main.jsx` with your Auth0 configuration
   - Ensure `REACT_APP_AUTH0_DOMAIN` and `REACT_APP_AUTH0_CLIENT_ID` are set

3. **Run the development server:**
   ```bash
   cd frontend
   npm run dev
   ```
   Frontend runs on `http://localhost:5173`

---

## Data Files & Storage

### CVE Database (`backend/cve_data.txt`)
Human-readable text format with entries separated by blank lines:
```
CVE-2024-12345
Severity: critical
Description: RCE vulnerability in unsafe deserialization
Patch: Update to patched version

CVE-2025-00001
Severity: medium
Description: Path traversal vulnerability in file upload handler
Patch: Normalize and validate filenames
```

**Parser logic:** Each entry starts with a CVE ID, followed by `Key: Value` lines. The function normalizes IDs to uppercase for case-insensitive lookups.

### Scan Results (`backend/scan_results.json`)
JSON format with project IDs as keys:
```json
{
  "project_123": {
    "sast": [
      {"file": "auth/login.py", "issue": "SQL Injection", "severity": "high"}
    ],
    "dast": [
      {"url": "/login", "issue": "Reflected XSS", "severity": "high"}
    ]
  }
}
```

### Tickets Database (`backend/tickets.db`)
SQLite database with schema:
```sql
CREATE TABLE tickets(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  severity TEXT,
  description TEXT
)
```

**To inspect tickets:**
```bash
python -c "import sqlite3; conn = sqlite3.connect('backend/tickets.db'); cur = conn.cursor(); cur.execute('SELECT * FROM tickets'); print(cur.fetchall()); conn.close()"
```

### Feedback Log (`backend/feedback.jsonl`)
NDJSON format (newline-delimited JSON), one entry per line:
```json
{"timestamp": "2025-12-10T12:34:56Z", "user": {"sub": "auth0|123", "email": "user@example.com"}, "feedback": "up", "question": "Show CVE details", "response": "CVE-2024-12345..."}
{"timestamp": "2025-12-10T12:35:12Z", "user": {"sub": "auth0|123", "email": "user@example.com"}, "feedback": "down", "question": "Create a ticket", "response": "..."}
```

---

## API Endpoints

### 1. `/api/ai-assistant` (Streaming)
**Method:** `POST`

**Request:**
```json
{
  "message": "Show me the CVE details for CVE-2024-12345",
  "history": [
    {"role": "user", "text": "What security issues are in project_123?"},
    {"role": "assistant", "text": "Let me check..."}
  ]
}
```

**Response:** Streaming text (media-type: `text/plain`)
- Partial text chunks streamed incrementally
- Frontend displays chunks as they arrive

**Headers:** `Authorization: Bearer <auth0-token>`

### 2. `/api/ai-assistant/json` (Structured JSON)
**Method:** `POST`

**Request:** Same as `/api/ai-assistant`

**Response:**
```json
{
  "ok": true,
  "assistant": "The CVE-2024-12345 is a critical RCE vulnerability...",
  "tool_calls": [
    {
      "tool": "get_cve_info",
      "input": "CVE-2024-12345",
      "output": {
        "severity": "critical",
        "description": "RCE vulnerability in unsafe deserialization",
        "patch": "Update to patched version"
      }
    }
  ]
}
```

**Use case:** Testing, debugging, or integrating with systems that need structured tool-call traces.

### 3. `/api/feedback`
**Method:** `POST`

**Request:**
```json
{
  "feedback": "up",
  "question": "What is CVE-2024-12345?",
  "response": "CVE-2024-12345 is a critical RCE..."
}
```

**Response:**
```json
{"ok": true}
```

**Headers:** `Authorization: Bearer <auth0-token>`

**Behavior:** Appends entry to `backend/feedback.jsonl` with timestamp and user info.

---

## Tool-Calling Flow

### Example: User asks to create a ticket

1. **User Input:**
   ```
   "Create a ticket for a high severity SQL injection found in login.py"
   ```

2. **Frontend:**
   - Sends POST request to `/api/ai-assistant`
   - Includes message and recent history

3. **Backend (ai_assistant endpoint):**
   - Receives request
   - Builds message list with history (last ~10 messages)
   - Invokes `security_agent.invoke({"messages": [...]})`

4. **Agent (LangChain):**
   - LLM (GPT-4o-mini) receives the prompt and tool definitions
   - LLM decides to call `create_ticket` with:
     - `severity: "high"`
     - `desc: "SQL injection found in login.py"`

5. **Tool Execution (tools.py):**
   - `create_ticket("high", "SQL injection found in login.py")` is called
   - Function:
     - Opens/creates SQLite database (`backend/tickets.db`)
     - Inserts row into `tickets` table
     - Logs the tool call with `append_call("create_ticket", input, output)`
     - Returns `{"status": "ticket_created", "severity": "high", "desc": "..."}`

6. **Agent Response:**
   - LLM receives tool output
   - Generates final response: "I've created a ticket for the SQL injection vulnerability..."
   - Response is streamed back to frontend

7. **Frontend Display:**
   - Displays streaming response in chat UI
   - Shows assistant message with thumbs up/down buttons
   - If user provides feedback, POSTs to `/api/feedback`

---

## Tool Definitions (Pydantic Schemas)

Each tool is defined with a `StructuredTool` that includes a Pydantic schema:

```python
class CreateTicketInput(BaseModel):
    severity: str = Field(description="Severity level: 'low', 'medium', 'high', or 'critical'")
    desc: str = Field(description="Detailed description of the security issue")

StructuredTool.from_function(
    func=create_ticket,
    name="create_ticket",
    description="Create a security ticket with severity and description.",
    args_schema=CreateTicketInput
)
```

**Why StructuredTool?**
- Handles multi-argument functions correctly
- Converts LLM function-calling JSON to keyword arguments
- Provides clear parameter descriptions to the LLM
- Ensures type safety and validation

---

## Per-Request Tool-Call Logging

The backend uses Python's `contextvars` module to track tool calls per-request:

```python
# tools.py
_call_log_var: contextvars.ContextVar[list] = contextvars.ContextVar("call_log", default=None)

def start_call_log():
    lst: list = []
    _call_log_var.set(lst)
    return lst

def get_call_log():
    return _call_log_var.get() if _call_log_var.get() is not None else []

def append_call(tool: str, inp, outp):
    lst = _call_log_var.get()
    if lst is not None:
        lst.append({"tool": tool, "input": inp, "output": outp})
```

**Flow:**
1. Each request calls `start_call_log()` to initialize a per-request list
2. Each tool execution calls `append_call()` to log the invocation
3. After agent finishes, `/api/ai-assistant/json` retrieves logs via `get_call_log()`

---

## Frontend Components

### App.jsx
- **State:**
  - `messages` — conversation history (user + assistant turns)
  - `query` — current user input
  - `responseText` — streaming response buffer
  - `feedbackByIndex` — per-message feedback tracking
  - `isLoading` — request in progress flag

- **Key Functions:**
  - `send()` — builds history, POSTs to `/api/ai-assistant`, consumes streaming response
  - `handleMessageFeedback(index, type)` — posts per-message feedback to `/api/feedback`
  - `copyResponse()` — copies assistant response to clipboard

- **UI Elements:**
  - Chat bubbles (user & assistant)
  - Per-message thumbs up/down buttons
  - Suggestion chips (quick prompts)
  - Streaming indicator
  - Input field with Enter-to-send

### Styling (index.css)
- Classic card-based UI with chat bubbles
- Avatars for user/AI
- Custom scrollbar for chat panel
- Responsive footer with input field
- One-screen layout (no page scroll; internal chat scroll)

---

## Environment Configuration

### `.env` (Backend)
```
OPENAI_API_KEY=sk-...
AUTH0_DOMAIN=your-domain.auth0.com
AUTH0_CLIENT_ID=your-client-id
```

### `.env.local` (Frontend, if using)
```
VITE_AUTH0_DOMAIN=your-domain.auth0.com
VITE_AUTH0_CLIENT_ID=your-client-id
VITE_AUTH0_REDIRECT_URI=http://localhost:5173
```

---

## Testing Tool-Calling

### Via curl (testing `/api/ai-assistant/json`):

```bash
curl -X POST http://localhost:8000/api/ai-assistant/json \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <your-auth-token>" \
  -d '{
    "message": "Get scan results for project_123"
  }'
```

**Expected response:**
```json
{
  "ok": true,
  "assistant": "I found the scan results for project_123...",
  "tool_calls": [
    {
      "tool": "get_scan_results",
      "input": "project_123",
      "output": {
        "sast": [...],
        "dast": [...]
      }
    }
  ]
}
```

### Via UI:
1. Open `http://localhost:5173` in browser
2. Login with Auth0
3. Ask a question like:
   - "Show me the CVE details for CVE-2024-12345"
   - "Create a high severity ticket for SQL injection in login.py"
   - "Get scan results for project_123"
4. Watch the LLM decide which tool to call and display the response

---

## Troubleshooting

### Backend Issues

**ImportError: No module named 'openai'**
```bash
pip install -r requirements.txt
```

**OPENAI_API_KEY not set**
- Ensure `.env` file exists in `backend/` directory
- Check that `OPENAI_API_KEY` is correctly set

**Tool call fails with "Too many arguments"**
- Ensure tools use `StructuredTool.from_function()` with `args_schema`
- Check Pydantic schema Field definitions match function parameters

### Frontend Issues

**Auth0 login fails**
- Verify Auth0 domain and client ID in configuration
- Ensure redirect URI is registered in Auth0 dashboard

**Streaming response not displaying**
- Check browser DevTools Network tab for `/api/ai-assistant` response
- Verify CORS settings in `main.py` allow frontend origin

### Database Issues

**tickets.db not found**
- The database is created automatically on first `create_ticket` call
- Check `backend/` directory for `tickets.db` file

**CVE lookup returns empty dict**
- Verify `cve_data.txt` format: blank lines separate entries, first line is CVE ID
- Check CVE ID format matches file entries (case-insensitive)

---

## Project Structure

```
ai-security-assistant-validated/
├── backend/
│   ├── main.py                 # FastAPI app & endpoints
│   ├── agent.py                # LangChain agent & tool definitions
│   ├── tools.py                # Tool functions & per-request logging
│   ├── auth.py                 # Auth0 JWT verification
│   ├── requirements.txt         # Python dependencies
│   ├── cve_data.txt            # Human-readable CVE database
│   ├── cve_data.json           # JSON CVE backup
│   ├── scan_results.json       # SAST/DAST results
│   ├── feedback.jsonl          # User feedback log (created on first submission)
│   └── tickets.db              # SQLite ticket database (created on first ticket)
├── frontend/
│   ├── src/
│   │   ├── App.jsx             # Main React component
│   │   ├── main.jsx            # React entry point
│   │   └── index.css           # Styling
│   ├── package.json
│   ├── vite.config.js
│   └── index.html
├── docker-compose.yml          # Docker Compose configuration
└── README.md                   # This file
```

---

## Next Steps & Enhancements

- [ ] Add database persistence for conversation history per-user
- [ ] Implement more specialized tools (SBOM analysis, dependency checking, etc.)
- [ ] Add admin dashboard to review feedback and tickets
- [ ] Integrate with real SAST/DAST scanners (SonarQube, Burp, etc.)
- [ ] Add role-based access control (RBAC) for admin vs. user endpoints
- [ ] Implement caching for frequent CVE lookups
- [ ] Add webhook support for auto-ticket creation from CI/CD systems
- [ ] Containerize with Docker for production deployment

---

## License

This project is provided as-is for educational and demonstration purposes.

---

## Support

For issues or questions, refer to the troubleshooting section or check backend logs:
```bash
# View uvicorn logs
tail -f backend.log
```

---

**Last Updated:** December 10, 2025
