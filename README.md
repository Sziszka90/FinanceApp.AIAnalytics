# Finance App AI Analytics

A Python service that categorizes finance transactions with Azure OpenAI and exchanges jobs and results with the backend through RabbitMQ queues.

## Request flow

```text
Backend -> request queue -> AI analytics -> result queue -> Backend
                                  |                            |
                                  v                            v
                              Azure OpenAI             applies categories
```

The backend publishes PDF imports to `financeapp.transactions.pdf.requests`. AIAnalytics submits the PDF to an Azure OpenAI vision capable deployment using the Responses API and requests strict statement JSON. It checks extracted debit and credit totals against the transaction rows and reconciles opening and closing balances when those values are present. If validation fails, a bounded LangChain agent receives the discrepancies and decides how to focus a re-read of the original PDF. Its extraction tool validates every candidate and returns the latest issues to the agent, which can make up to two targeted repair attempts. AIAnalytics publishes only a validated result to `financeapp.transactions.pdf.results`; if repair fails, the import returns an error rather than retrying the same inconsistent extraction through RabbitMQ. Transient processing failures continue to use the existing three-attempt queue retry. PDF extraction requires a deployment that accepts PDF file input and structured outputs. PDFs are limited to 10 MB, and uploaded statement bytes travel through RabbitMQ; restrict broker access accordingly. The reconciliation check detects inconsistencies among extracted values; it cannot independently confirm that all values were read correctly from the PDF.

The backend publishes matching jobs to `financeapp.transactions.match.requests`. The AI Analytics service validates each job and publishes the transaction-to-category mapping in its result message on `financeapp.transactions.match.results`. The backend applies and saves those categories on the transactions. Backend result-processing failures are retried up to three times through a shared 10-second TTL retry queue; malformed or exhausted results are retained in `financeapp.transactions.match.results.dead` for inspection. Invalid request messages are routed to their respective dead letter queues.

For monthly analysis, the frontend calls the authenticated backend endpoint `POST /api/v1/transactions/monthly-insights`. The backend calls AIAnalytics with its service token and forwards the authenticated user's access token in the `X-Backend-User-Token` header. AIAnalytics uses the user token to call the backend's read-only MCP tools and returns up to three insight cards.

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant Backend as Backend API and MCP
    participant AI as AIAnalytics agent
    participant Model as Azure OpenAI

    User->>Frontend: Select month
    Frontend->>Backend: Request monthly insights (session cookie)
    Backend->>AI: Request insights (service token + user token)
    AI->>Model: Select transaction tool
    Model-->>AI: Tool call arguments
    AI->>Backend: MCP request (user token)
    Backend-->>AI: Monthly transaction context
    AI->>Model: Create evidence-based insight cards
    Model-->>AI: Up to three insight cards
    AI-->>Backend: Monthly insights response
    Backend-->>Frontend: Monthly insights response
    Frontend-->>User: Display insight cards
```

```http
POST /aianalytics/monthly-insights
Authorization: Bearer <AI Analytics service token>
X-Backend-User-Token: <FinanceApp user access token>
Content-Type: application/json

{"year": 2026, "month": 11, "lookbackMonths": 6}
```

Configure `MCP_API_BASE_URL` with the backend MCP endpoint URL, including `/api/v1/mcp`. For local development, use `http://localhost:65029/api/v1/mcp`; AppHost sets this automatically. Producers publish directly to named queues through RabbitMQ's default exchange; there are no custom exchanges or bindings. `/wakeup` is a liveness endpoint.

For purchase planning, `POST /aianalytics/purchase-plan` receives the original price and currency and a `minimumBalance` in the user's account currency. Requests without `minimumBalance` use zero. The service retrieves the financial context, calculates the projected balance and estimated monthly savings, and estimates any shortfall and extra saving time. The model explains the calculated result, and a plain-language estimate is available if the model call fails.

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


## Development checks

```bash
uv run --no-sync ruff check .
uv run --no-sync mypy
uv run --no-sync pytest
```

GitHub Actions runs those checks on pull requests. Container publishing and the infrastructure deployment trigger run only after checks pass on a push to `main` or a manual workflow dispatch.

Runtime dependencies are declared in `pyproject.toml` and locked in `uv.lock`. Development tool versions are pinned in `requirements-dev.txt`. After changing runtime dependencies, run `uv lock` and commit both files.

## Deployment

The AI Analytics service is containerized in `AIAnalytics.Dockerfile` and deployed to Azure Container Apps through the repository's GitHub Actions workflow. The workflow publishes the `finance-app-aianalytics` image and passes its tag to the infrastructure workflow as `aiAnalyticsImageTag`. Configure the `ai-analytics-api-token` Key Vault secret and the Container App managed identity for runtime access.

## Related projects

- [FinanceApp.Backend](https://github.com/Sziszka90/FinanceApp.Backend)
- [FinanceApp.Frontend](https://github.com/Sziszka90/FinanceApp.Frontend)
