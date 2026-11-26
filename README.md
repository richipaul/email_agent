# ProspectAI — Autonomous AI Sales Development Representative (AI SDR)

> **Zero-Budget-First, Local-First Multi-Agent Sales Automation Platform**  
> Powered by Python, FastAPI, SQLite (WAL mode), LangGraph, and Ollama (`qwen3:1.7b`), with an enterprise dark glassmorphic dashboard.

---

## 1. Project Overview & Capabilities

ProspectAI is an autonomous AI Sales Development Representative designed to relieve business founders and sales teams from manual, repetitive prospecting and outreach tasks. 

Unlike basic chatbot wrappers or static email blast templates, ProspectAI is architected around **7 specialized AI agents** coordinated by a central LangGraph state orchestrator:

1. **Lead Discovery Agent:** Discovers verified business prospects matching target customer profiles and enforces strict de-duplication.
2. **Company Research Agent:** Analyzes business scale, public website details, and identifies concrete operational pain points.
3. **Lead Qualification Agent:** Applies a strict 0–100 rubric across 5 dimensions (Industry Fit, Product Need, Scale, Contact Relevance, Data Completeness) and assigns priority tiers.
4. **Email Generation Agent:** Crafts personalized, concise business outreach emails with clear value hooks and mandatory opt-out footers.
5. **Email Outreach Agent:** Enforces human approvals, daily sending limits, suppression checks, and provider delivery (Safe Test Mode by default).
6. **Reply Management Agent:** Understands conversation context, classifies replies into 10 sentiment categories, drafts tailored responses, and immediately suppresses opt-outs.
7. **Follow-up Agent:** Nurtures non-responsive prospects with interval-based, strictly capped follow-up sequences.

---

## 2. Technical Architecture

```mermaid
flowchart TD
    User([User / Browser Dashboard]) -->|Interactions & Approvals| API[FastAPI Backend Engine]
    API --> DB[(SQLite Database - WAL Mode)]
    API --> Orchestrator[LangGraph Central Orchestrator]

    subgraph "Specialized AI Agents"
        Orchestrator --> Agent1[Agent 1: Lead Discovery]
        Orchestrator --> Agent2[Agent 2: Company Research]
        Orchestrator --> Agent3[Agent 3: Lead Qualification]
        Orchestrator --> Agent4[Agent 4: Email Generation]
        Orchestrator --> Agent5[Agent 5: Email Outreach]
        Orchestrator --> Agent6[Agent 6: Reply Management]
        Orchestrator --> Agent7[Agent 7: Follow-up]
    end

    Agent2 & Agent3 & Agent4 & Agent6 --> LLM[Local Ollama / Qwen3:1.7b]
    Agent5 --> EmailBridge[Email Provider Bridge]
    EmailBridge -->|Safe Test Mode| Simulator[Test Dispatch Simulator]
    EmailBridge -->|Live Mode| GmailResend[Gmail API / Resend / SMTP]
```

### Hardware Optimization & Zero-Budget Design
- **CPU & RAM friendly:** Optimized for low-spec developer hardware (Intel Core i5-7500T, 8 GB RAM, no GPU required).
- **Single-model local inference:** Uses Ollama with lightweight models such as `qwen3:1.7b` or `qwen2.5:1.5b`.
- **Offline Tolerance:** Includes an automatic, deterministic fallback engine so the platform remains fully operative, navigable, and testable even when Ollama is offline or starting.
- **Zero-Daemon Overhead:** Operates with asynchronous SQLite using Write-Ahead Logging (WAL) for high concurrency without requiring Docker or Redis.

---

## 3. Quickstart & Installation Guide

### Prerequisites
- Python 3.11+
- Web browser (Chrome, Edge, Brave, Firefox)
- (Optional) [Ollama](https://ollama.com/) running locally on `http://localhost:11434`

### Step 1: Clone & Environment Setup
Open PowerShell or your terminal in the project directory:

```powershell
# Navigate to project
cd "c:\Users\Richi Paul\Desktop\email_agent"

# Activate Python virtual environment
.\backend\.venv\Scripts\Activate.ps1
```

*(Note: The virtual environment at `backend/.venv` is pre-configured with all required dependencies including `fastapi`, `sqlalchemy`, `aiosqlite`, `langgraph`, and `ollama`.)*

### Step 2: Launch ProspectAI
Start the unified application:

```powershell
python backend/run_backend.py
```

Output:
```text
Starting ProspectAI on http://127.0.0.1:8000 ...
Initializing ProspectAI database...
ProspectAI backend started successfully.
```

### Step 3: Open the Dashboard
Open your browser to:
👉 **[http://127.0.0.1:8000](http://127.0.0.1:8000)**

API Documentation (Swagger UI) is available at:
👉 **[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)**

---

## 4. Dashboard User Guide

### 1. Overview Dashboard (`/`)
- Live sales metrics: Total Discovered Leads, Qualified Leads, Delivered Emails, Reply Rate, Positive Response Rate, Meetings Requested, and Bounce Rate.
- 7-day outreach trend performance chart.
- Visual Lead Conversion Funnel.
- Real-time audit trail and AI agent execution status.

### 2. Lead Database (`/leads`)
- Search and filter by company, email, industry, score, and status.
- **Dossier Modal:** Inspect company research, identified operational pain points, and scoring rationale.
- **Actions:** 1-click on-demand "Research" and "Score" triggers.
- **CSV Management:** Import lead lists via CSV or export your database.

### 3. Lead Discovery (`/discovery`)
- Enter your natural language target audience description (e.g., *"Find manufacturing companies in West Bengal needing industrial IoT energy monitoring"*).
- Specify target industry, location, decision-maker role, and prospect count.
- Watch live agent discovery progress and view verified prospects in real time.

### 4. Campaign Manager (`/campaigns`)
- Create campaigns linked to specific product profiles and value propositions.
- **Human Approval Gate:** Campaigns require explicit approval before activation.
- **Email Generation:** Generate personalized cold outreach drafts for qualified prospects.
- **Drafts Review Drawer:** Preview personalized subject lines and bodies, edit, approve, or reject.
- **Outreach Control:** Start, Pause, Resume, Stop, and Dispatch Batch.

### 5. Smart Email Inbox (`/inbox`)
- View threaded email conversations.
- **Inbound Reply Simulator:** Test how the AI classifies different prospect replies:
  - *Interested / Meeting Request*
  - *Asking for Information*
  - *Polite Decline*
  - *Opt-out / Unsubscribe*
- **AI Suggested Response:** Review and approve AI-generated draft replies with a single click.

### 6. Interested Leads (`/interested`)
- Dedicated high-intent pipeline view displaying prospects who requested meetings or expressed buying interest.
- Recommended next executive action and direct access to conversation threads.

### 7. AI Agent Monitor (`/monitor`)
- Live status tiles for all 7 specialized agents.
- Real-time audit log showing timestamped agent actions, status, and execution details.

### 8. Settings & Suppression (`/settings`)
- AI model preferences and Ollama health monitoring.
- Outreach rate limits (Daily limits, follow-up intervals).
- **Global Suppression List:** Manage opted-out or blocked email addresses.

---

## 5. Security & Responsible Outreach

1. **Safe Test Mode by Default:** All outbound emails are simulated safely by default. Real emails are never dispatched without explicit configuration.
2. **Mandatory Human-in-the-Loop:** Campaigns and email drafts require human approval before sending.
3. **Automatic Opt-out Suppression:** Inbound replies containing unsubscribe requests (*"stop"*, *"unsubscribe"*, *"remove me"*) automatically update lead status and add the address to the global suppression list.
4. **Never Fabricate Claims:** Agents are explicitly instructed to avoid fabricating customer relationships, case studies, or unverified contact information.

---

## 6. Running Tests

To run the complete automated test suite:

```powershell
$env:PYTHONPATH="backend"
.\backend\.venv\Scripts\python.exe -m pytest backend\tests\test_api.py -v
```

All 7 integration tests verify:
- Health check and provider status
- Product CRUD operations
- Autonomous lead discovery and qualification scoring
- Campaign lifecycle, email generation, and test outreach
- Accurate analytics computation without data fabrication
- Agent monitor status reporting
- Global suppression list enforcement
