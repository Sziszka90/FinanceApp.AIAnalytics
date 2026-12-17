# Finance App AI Analytics

A Python service that categorizes finance transactions with Azure OpenAI and exchanges jobs and results with the backend through RabbitMQ queues.

## Request flow

```text
Frontend -> Backend -> PDF request queue -> AIAnalytics -> PDF result queue -> Backend
                                              |
                                              v
                                         Azure OpenAI
```

### PDF statement import

The frontend uploads a statement through the authenticated backend endpoint `POST /api/v1/transactions/import`. The backend validates the PDF signature and 10 MB size limit, assigns a correlation ID, records the job as queued, and publishes the PDF bytes and the user's selected bank prompt to `financeapp.transactions.pdf.requests`. The upload returns `202 Accepted`; the frontend can follow the import status by correlation ID.

AIAnalytics validates the queued job and PDF, then sends the original PDF to an Azure OpenAI deployment that supports PDF file input. The Responses API is asked for strict JSON matching the statement schema. Local validation checks transaction descriptions, dates, currency, amounts, and page numbers. When the statement includes totals or balances, it also compares extracted debit and credit totals with the transaction rows and checks that opening balance plus credits minus debits equals closing balance.

If the totals or balances do not reconcile, a bounded LangChain repair agent receives those discrepancies and chooses a focus for re-reading the original PDF. Its extraction tool performs and validates each candidate before returning the new issues or accepting the result. The implementation allows up to three repair attempts after the initial extraction. AIAnalytics publishes a successful result to `financeapp.transactions.pdf.results` only after validation passes. If the repair limit is reached without a valid extraction, AIAnalytics publishes a failure result instead of queueing the same inconsistent extraction again.

Transient processing failures use the PDF request retry queue, with up to three processing attempts in total. The backend consumes the result, checks its identifiers and import idempotency, converts amounts using the applicable exchange rates, and saves the transactions. It updates the import status and notifies the frontend through SignalR. It then queues transaction categorization as a separate job. Failed extraction results update the status and notify the frontend without creating transactions.

PDF bytes travel through RabbitMQ, so broker access should be restricted. Reconciliation catches inconsistencies among extracted values, but cannot independently prove that every value was read correctly from the source PDF.

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant Backend
    participant RequestQueue as PDF request queue
    participant AI as AIAnalytics
    participant Model as Azure OpenAI
    participant ResultQueue as PDF result queue
    participant MatchQueue as Categorization queue

    User->>Frontend: Upload bank statement PDF
    Frontend->>Backend: POST /api/v1/transactions/import
    Backend->>Backend: Validate PDF, assign correlation ID, set queued status
    Backend->>RequestQueue: Publish PDF job and bank prompt
    Backend-->>Frontend: 202 Accepted with correlation ID

    RequestQueue->>AI: Deliver PDF job
    AI->>AI: Validate job and PDF signature and size
    AI->>Model: Extract statement using strict JSON schema
    Model-->>AI: Structured statement
    AI->>AI: Validate fields, totals, and balances

    alt Initial extraction passes validation
        AI->>ResultQueue: Publish successful result
    else Totals or balances do not reconcile
        loop While issues remain, up to 3 targeted repair attempts
            AI->>Model: Re-read original PDF with issues and repair focus
            Model-->>AI: Candidate statement
            AI->>AI: Validate candidate
        end
        AI->>ResultQueue: Publish validated result or failure
    end

    ResultQueue->>Backend: Deliver extraction result
    Backend->>Backend: Check identifiers and deduplicate import
    alt Successful validated result
        Backend->>Backend: Convert and save transactions
        Backend-->>Frontend: Update status and notify via SignalR
        Backend->>MatchQueue: Queue transaction categorization
    else Failed extraction
        Backend-->>Frontend: Set failed status and notify via SignalR
    end
```

The backend publishes matching jobs to `financeapp.transactions.match.requests`, including transaction descriptions, allowed group names, and user categorization rules. AIAnalytics validates the job, asks Azure OpenAI to map the descriptions to groups, and requires the proposed mapping to pass a local validation tool before publishing it to `financeapp.transactions.match.results`. The backend applies and saves the results, giving the user's explicit categorization rules precedence, then notifies the frontend through SignalR. Backend result-processing failures are retried up to three times through a shared 10-second TTL retry queue; malformed or exhausted results are retained in `financeapp.transactions.match.results.dead` for inspection. Invalid request messages are routed to their respective dead letter queues.

```mermaid
sequenceDiagram
    participant Backend
    participant RequestQueue as Matching request queue
    participant AI as AIAnalytics
    participant Model as Azure OpenAI
    participant Validator as Local validation tool
    participant ResultQueue as Matching result queue
    participant Frontend

    Backend->>Backend: Build job with transaction names, allowed groups, user rules, and correlation ID
    Backend->>RequestQueue: Publish matching job with correlation ID
    RequestQueue->>AI: Deliver job
    AI->>AI: Validate job fields and limits
    AI->>Model: Request transaction-to-group mapping with correlation context
    Model-->>AI: Proposed mapping
    AI->>Validator: Check requested transaction names and allowed group names
    Validator-->>AI: Validated mapping or validation error
    AI->>Model: Return validation result
    Model-->>AI: Final mapping
    AI->>AI: Confirm final mapping equals validated mapping
    AI->>ResultQueue: Publish result with the same correlation ID
    ResultQueue->>Backend: Deliver result
    Backend->>Backend: Validate correlation ID and log result handling
    Backend->>Backend: Apply user rules and validated group assignments
    Backend->>Backend: Save transaction categories
    Backend-->>Frontend: SignalR notification to refresh transactions
```

For monthly analysis, the frontend calls the authenticated backend endpoint `POST /api/v1/transactions/monthly-insights`. The backend calls AIAnalytics with its service token and forwards the authenticated user's access token in the `X-Backend-User-Token` header. AIAnalytics uses the user token to call the backend's read-only MCP tools and returns up to three insight cards.

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant Backend as Backend API and MCP server
    participant AI as AIAnalytics service
    participant Model as Azure OpenAI

    User->>Frontend: Select month
    Frontend->>Backend: POST /api/v1/transactions/monthly-insights
    Backend->>AI: POST insights (service token + user token)
    AI->>Backend: Discover read-only MCP tools (user token)
    Backend-->>AI: Monthly context and top groups tools
    AI->>Model: Request structured insights with tool definitions
    Model-->>AI: Call get_monthly_transaction_context
    AI->>Backend: Call monthly context tool (user token)
    Backend-->>AI: Selected month and lookback transactions
    opt Model requests top transaction groups
        AI->>Backend: Call get_top_transaction_groups (user token)
        Backend-->>AI: Group totals for requested date range
    end
    AI->>Model: Generate up to three evidence-based insight cards
    Model-->>AI: Structured insight response
    AI->>AI: Require successful context call and validate response
    AI-->>Backend: Monthly insights response
    Backend-->>Frontend: Monthly insights response
    Frontend-->>User: Display insight cards
```

The monthly insights agent discovers the backend's read-only MCP tools, then uses Azure OpenAI to select and call the transaction context tool. The agent must call `get_monthly_transaction_context` successfully before it can return a structured response. The optional top-groups tool can provide additional transaction group totals.

```http
POST /aianalytics/monthly-insights
Authorization: Bearer <AI Analytics service token>
X-Backend-User-Token: <FinanceApp user access token>
Content-Type: application/json

{"year": 2026, "month": 11, "lookbackMonths": 6}
```

Configure `MCP_API_BASE_URL` with the backend MCP endpoint URL, including `/api/v1/mcp`. For local development, use `http://localhost:65029/api/v1/mcp`; AppHost sets this automatically. Producers publish directly to named queues through RabbitMQ's default exchange; there are no custom exchanges or bindings. `/wakeup` is a liveness endpoint.

For purchase planning, `POST /aianalytics/purchase-plan` receives the original price and currency and a `minimumBalance` in the user's account currency. Requests without `minimumBalance` use zero. The service retrieves the financial context, calculates the projected balance and estimated monthly savings, and estimates any shortfall and extra saving time. The model explains the calculated result, and a plain-language estimate is available if the model call fails.

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant Backend as Backend API and job store
    participant Queue as Purchase planning queue
    participant Worker as Backend queue worker
    participant AI as AIAnalytics
    participant MCP as Backend MCP server
    participant Model as Azure OpenAI

    User->>Frontend: Submit item, price, date, and minimum balance
    Frontend->>Backend: POST /api/v1/transactions/purchase-plan
    Backend->>Backend: Validate request and store job with user token
    Backend->>Queue: Publish correlation ID
    Backend-->>Frontend: 202 Accepted with correlation ID

    Queue->>Worker: Deliver planning job
    Worker->>Backend: Load request and user token
    Worker->>AI: POST /aianalytics/purchase-plan (service token + user token)
    AI->>MCP: Call get_purchase_planning_context
    MCP-->>AI: Balance, converted price, and recent transactions
    AI->>AI: Calculate projected balances and savings shortfall
    AI->>Model: Explain calculated plan with structured output (10-second timeout)
    alt Model explanation succeeds
        Model-->>AI: Structured explanation
    else Model is unavailable or times out
        AI->>AI: Keep deterministic plain-language explanation
    end
    AI-->>Worker: Purchase plan response
    Worker->>Backend: Store completed result and clear user token

    Frontend->>Backend: GET /api/v1/transactions/purchase-plan/{correlationId}
    Backend-->>Frontend: Job status and result
    Frontend-->>User: Display purchase plan
```

## Code layout

- `factories/agent_factory.py` creates Azure model clients and LangChain agents with prompt caching settings.
- `agents/transaction_matching_agent.py`, `monthly_insights_agent.py`, and `pdf_repair_agent.py` each run one model workflow. PDF extraction validation's callable tool lives in `agents/tools/pdf_extraction_validator.py`.
- `services/transaction_matching/transaction_job_handler.py` owns the matching queue message and publishes its result. `services/insights/monthly_service.py` obtains MCP tools and shapes the HTTP response.
- `services/pdf/` handles PDF queue messages, extraction, formatting, and validation. `agents/prompts/` stores prompts by feature; `agents/prompts/service.py` exposes them through `PromptService`.

## Run locally

Install [uv](https://docs.astral.sh/uv/) and the Python version declared in `pyproject.toml`, then:

```bash
uv sync
uv pip install --python .venv/bin/python -r requirements-dev.txt
cp .env.example .env.local
```

Set local values in `.env.local`. Leave `KEY_VAULT_URI` empty to use local secrets without Azure Key Vault. If Key Vault is enabled, sign in with an Azure developer credential and grant the identity access to the configured vault. The service also needs Azure OpenAI. RabbitMQ is required for PDF import and transaction matching; set `RABBITMQ_ENABLED=false` to run HTTP analytics endpoints without local RabbitMQ.

Set `CORS_ALLOWED_ORIGINS` to the comma-separated frontend origins allowed to call AIAnalytics. Local development defaults to `http://localhost:4200` and `http://127.0.0.1:4200`.

Start the service with the local environment file explicitly loaded:

```bash
uv run --env-file .env.local --no-sync python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

The production image includes the tracked `.env.production` file for non-secret settings and loads it when the container starts. Secrets are read from Azure Key Vault using `DefaultAzureCredential`; the Container App's managed identity needs the **Key Vault Secrets User** role. Azure supplies `AZURE_CLIENT_ID` so the SDK selects the user-assigned identity.

## Configuration

Configuration is parsed once at startup into a typed settings object. Local development uses the ignored `.env.local`; the production image uses the non-secret, tracked `.env.production`.

The OpenAI key is read from `AZURE_OPENAI_API_KEY` or `OPENAI_API_KEY`. Set `AZURE_OPENAI_PDF_DEPLOYMENT_NAME` when PDF extraction uses a different vision capable deployment; otherwise it uses `AZURE_OPENAI_DEPLOYMENT_NAME`. Key Vault secret names map to application environment variables:

| Key Vault secret | Environment variable |
| --- | --- |
| `ai-analytics-api-token` | `API_TOKEN` |
| `openai-api-key` | `OPENAI_API_KEY` |
| `rabbitmq-password` | `RABBITMQ_PASS` |
| `cache-connection-string` | `REDIS_URL` (LangGraph checkpoints and shared provider limits) |
| `massive-api-key` | `MASSIVE_API_KEY` (optional; Massive is not called when absent) |
| `sec-user-agent` | `SEC_USER_AGENT` (SEC API contact identification) |


## Development checks

```bash
uv run --no-sync ruff check .
uv run --no-sync mypy
uv run --no-sync pytest
```

GitHub Actions runs those checks on pull requests. Container publishing and the infrastructure deployment trigger run only after checks pass on a push to `main` or a manual workflow dispatch.

Runtime dependencies are declared in `pyproject.toml` and locked in `uv.lock`. Development tool versions are pinned in `requirements-dev.txt`. After changing runtime dependencies, run `uv lock` and commit both files.

## Investment research workflow

The investment analysis worker consumes `financeapp.investments.analysis.requests` and publishes results to `financeapp.investments.analysis.results`. It validates the request, claims a Redis idempotency lock, and runs a LangGraph workflow that calculates metrics, searches for news and filings, investigates relevant findings, and validates a structured report. Redis checkpoint recovery is required; the consumer fails closed when `REDIS_URL` is unavailable. The graph thread ID is the request correlation ID.

```mermaid
sequenceDiagram
    actor User
    participant Frontend as Angular Investments page
    participant Backend as .NET Backend API
    participant DB as Database
    participant Requests as RabbitMQ analysis request queue
    participant Worker as AIAnalytics worker
    participant Redis as Redis locks and checkpoints
    participant Graph as LangGraph workflow
    participant Agent as Deep Agent
    participant Azure as Azure OpenAI
    participant Sources as Massive and SEC EDGAR
    participant Results as RabbitMQ analysis result queue

    User->>Frontend: Start analysis
    Frontend->>Backend: POST /api/v1/investments/analyses
    Backend->>DB: Save analysis and immutable price snapshot
    Backend->>Requests: Publish job with analysis ID and correlation ID
    Backend-->>Frontend: Return analysis ID
    Requests->>Worker: Deliver analysis job
    Worker->>Redis: Claim idempotency lock
    Worker->>Results: Publish Running status
    Results->>Backend: Deliver progress status
    Backend->>DB: Update analysis status
    Backend-->>Frontend: SignalR status update

    Worker->>Graph: Invoke using correlation ID as thread ID
    Graph->>Graph: Calculate returns and risk metrics deterministically
    Graph->>Sources: Search news and filings for the selected period
    Sources-->>Graph: Results or source availability status
    Graph->>Agent: Investigate relevant findings
    Agent->>Azure: Choose investigation steps
    Agent->>Sources: Read news, corporate actions, and SEC evidence
    Sources-->>Agent: Dated source records
    Agent->>Azure: Summarize evidence and alternative explanations
    Agent-->>Graph: Investigation and collected source evidence
    Graph->>Azure: Generate structured report
    Azure-->>Graph: Pydantic report fields
    Graph->>Graph: Validate source IDs and cutoff dates
    Graph-->>Worker: Validated report
    Worker->>Results: Publish completed report and audit metadata
    Results->>Backend: Deliver final result
    Backend->>DB: Persist report, model config, and skill hashes
    Backend-->>Frontend: SignalR completion update
    Frontend-->>User: Show report and sources

    opt Transient worker failure
        Worker->>Requests: Retry up to three attempts
        opt Retry limit reached
            Worker->>Results: Publish failed status
        end
    end
```

Deep Agents progressively loads the native skill files in `skills/`. Each analysis attempts the news and filing searches when their providers are configured; unavailable sources and searches with no results are reported explicitly. The agent can use read-only Massive news/corporate-action tools and SEC EDGAR filing/facts tools for further research. External documents are untrusted; source IDs and publication dates are checked before evidence may appear in the report. The report describes sourced risks and developments to watch without predicting prices.

Local setup: run Redis, then set `REDIS_URL=redis://localhost:6379/0`. To use SEC tools, replace the example `SEC_USER_AGENT` with an identifying application name and a real contact email. To use Massive news/corporate-action tools, configure `MASSIVE_API_KEY` locally or the optional `massive-api-key` Key Vault secret. The backend shares the Redis rate-limit key for Massive's five-requests-per-minute plan. Use the same Redis cache connection for the backend and AIAnalytics service.

The backend defaults to synthetic prices and clearly labels reports and charts as synthetic demo data. Private real-price mode is opt-in with backend configuration `InvestmentMarketDataSettings:ProviderMode=MassivePersonal` and the `massive-api-key` secret. That mode is subject to the provider's personal-use license; do not enable it for a public demo without the appropriate redistribution rights. AIAnalytics does not cache or train on provider data.

Three deterministic test scenarios are in `tests/fixtures/investment_scenarios.json`: earnings-linked relative underperformance, split-adjusted prices around a stock split, and a large unexplained move with insufficient evidence. `tests/test_investment_analysis.py` verifies calculations, cutoff filtering, and the unknown-catalyst outcome.

## Deployment

The AI Analytics service is containerized in `AIAnalytics.Dockerfile` and deployed to Azure Container Apps through the repository's GitHub Actions workflow. The workflow publishes the `finance-app-aianalytics` image and passes its tag to the infrastructure workflow as `aiAnalyticsImageTag`. Configure the `ai-analytics-api-token` Key Vault secret and the Container App managed identity for runtime access.

## Related projects

- [FinanceApp.Backend](https://github.com/Sziszka90/FinanceApp.Backend)
- [FinanceApp.Frontend](https://github.com/Sziszka90/FinanceApp.Frontend)
