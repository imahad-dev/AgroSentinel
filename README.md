# AgroSentinel — Agents for Good Capstone

AgroSentinel is an AI-powered multi-agent system designed for smallholder tomato farmers. It enables farmers to upload a photo of a sick plant, automatically diagnoses the disease, provides plain-language treatment advice based on local weather and soil conditions, and (if specific risk and confidence thresholds are exceeded) drafts a structured insurance claim for the farmer's review and approval.

## System Architecture

```mermaid
graph TD
    %% Frontend and API Gateway
    Farmer[Farmer / Client Web App] -->|1. Upload Image & Coordinates| API[FastAPI Backend]
    
    %% Security Layer
    API -->|2. Validate & Rate Limit| Security[Core Security Guard]
    Security -->|3. Cleaned Input| Orchestrator[Orchestrator Agent]
    
    %% Orchestrator & Specialist Agents
    subgraph Multi-Agent System - Google ADK
        Orchestrator -->|Evaluate Image| VisionAgent[Vision Agent]
        Orchestrator -->|Retrieve Env Data| ConditionsAgent[Conditions Agent]
        ConditionsAgent -->|Returns metrics + trigger_met flag| Orchestrator
        Orchestrator -->|Synthesize Advice| AdvisoryAgent[Advisory Agent]
        Orchestrator -->|Draft claim - if triggered| ClaimsAgent[Claims Agent]
    end
    
    %% MCP Server & External APIs
    ConditionsAgent -->|4. Get weather/soil| MCPServer[Custom MCP Server]
    subgraph Custom MCP Server - Model Context Protocol
        MCPServer -->|Get Weather| OpenMeteo[Open-Meteo API]
        MCPServer -->|Get Soil Data| NASAPOWER[NASA POWER API]
    end
    
    %% Output
    Orchestrator -->|5. Advice & Draft Claim| API
    API -->|6. Render UI| Farmer
```

### Flow Description
1. **Upload & Validate**: The farmer uploads a photo of a tomato leaf alongside GPS coordinates. The FastAPI gateway filters this through the `core/security.py` module to validate file attributes, sanitize coordinates, and enforce rate limits.
2. **Orchestration**: The Orchestrator (built using Google ADK classes) manages execution:
   - **Vision Agent**: Analyzes the image to diagnose disease (Early Blight, Late Blight, TYLCV, or Healthy) and outputs a confidence score.
   - **Conditions Agent**: Checks live conditions at the GPS coordinates via the custom MCP Server, computes a disease-specific environmental risk score, and evaluates whether the combined confidence and risk thresholds are met. Returns the environmental metrics along with a `trigger_met` boolean flag.
   - **Advisory Agent**: Blends disease details and local weather/soil metrics into plain-language advice.
   - **Orchestrator decision gate**: The Orchestrator inspects the `trigger_met` flag returned by the Conditions Agent. If `True`, it invokes the Claims Agent. If `False`, no claim is drafted.
   - **Claims Agent**: Drafts a structured insurance claim schema using the data already validated upstream. It does not re-check thresholds itself — it trusts the Orchestrator's gating decision. It never auto-submits; the draft is presented to the farmer for review and confirmation.
3. **Response**: The coordinated output is piped back to the user interface.

---

## Folder Structure

```
AgroSentinel/
├── agents/                   # Google ADK Agents
│   ├── prompts/              # System prompt templates (.md)
│   ├── orchestrator.py       # Coordinating agent
│   ├── vision_agent.py       # Image classification model agent
│   ├── conditions_agent.py   # Environmental lookup agent
│   ├── advisory_agent.py     # Advisory writer agent
│   └── claims_agent.py       # Claim drafting agent
├── mcp_server/               # Model Context Protocol Server
│   ├── server.py             # Server registry & SDK runtime
│   └── tools/                # Integrations (Open-Meteo / NASA POWER)
├── core/                     # Common core utilities
│   └── security.py           # Rate limiting and input validators
├── api/                      # FastAPI Endpoint Router
│   └── main.py               # Main app router
├── frontend/                 # Client UI (HTML, CSS, JS)
├── deploy/                   # Cloud Run deployment assets
├── data/sample_images/       # Demonstration tomato disease photos
├── tests/                    # Unit & Integration tests
├── .env.example              # Environment variables template
├── .gitignore                # Git ignore entries
└── requirements.txt          # Python dependencies
```

---

## Setup and Installation

### Prerequisites
- Python 3.10+
- Google Cloud SDK (for Cloud Run deployment)

### Local Configuration

1. **Clone and Create Virtual Environment**:
   ```bash
   git clone <repo-url> AgroSentinel
   cd AgroSentinel
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

2. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure Environment Variables**:
   ```bash
   copy .env.example .env     # On Linux/macOS: cp .env.example .env
   ```
   Fill in your `GEMINI_API_KEY` inside `.env`.

4. **Running the Application**:
   *Instructions on how to start the FastAPI server and the MCP server will be detailed in later stages.*
