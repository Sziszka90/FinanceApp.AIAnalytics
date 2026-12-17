from contextlib import asynccontextmanager
import os
import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config.settings import get_settings, load_settings
from dependencies.global_exception_handler import global_exception_handler
from di.dependencies import get_rabbitmq_client
from services.transaction_matching.transaction_job_handler import TransactionJobHandler
from services.pdf.import_handler import PdfImportJobHandler
from agents.pdf_repair_agent import PdfStatementRepairAgent
from agents.prompts import PromptService
from factories.agent_factory import validate_azure_openai_configuration
from agents.monthly_insights_agent import MonthlyInsightsAgent
from services.logger_service import LoggerService
from services.insights.monthly_service import MonthlyInsightsService
from models.monthly_insights_request import MonthlyInsightsRequest
from models.monthly_insights_response import MonthlyInsightsResponse
from models.purchase_plan import PurchasePlanRequest, PurchasePlanResponse
from services.planning.purchase_service import PurchasePlanningService
from services.investments.analysis_handler import InvestmentAnalysisJobHandler


@asynccontextmanager
async def lifespan(app: FastAPI):
    # STARTUP
    load_settings()
    validate_azure_openai_configuration()
    rabbitmq_client = get_rabbitmq_client()
    rabbitmq_enabled = get_settings().rabbitmq_enabled
    try:
        if rabbitmq_enabled:
            await rabbitmq_client.initialize()
            queue_name = rabbitmq_client.rabbitmq_config.RabbitMqSettings.RequestQueue
            job_handler = TransactionJobHandler(rabbitmq_client)
            await rabbitmq_client.consume(queue_name, job_handler.handle)
            pdf_queue = rabbitmq_client.rabbitmq_config.RabbitMqSettings.PdfRequestQueue
            await rabbitmq_client.consume(
                pdf_queue,
                PdfImportJobHandler(
                    rabbitmq_client,
                    PromptService(),
                    PdfStatementRepairAgent(),
                ).handle,
            )
            investment_queue = rabbitmq_client.rabbitmq_config.RabbitMqSettings.InvestmentRequestQueue
            await rabbitmq_client.consume(investment_queue, InvestmentAnalysisJobHandler(rabbitmq_client).handle)
        else:
            LoggerService().warning(
                "RabbitMQ is disabled; transaction matching, PDF import and investment analysis consumers are not started"
            )
        yield
    # SHUTDOWN
    finally:
        if rabbitmq_enabled:
            await rabbitmq_client.close()


app = FastAPI(lifespan=lifespan)
cors_allowed_origins = tuple(
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:4200,http://127.0.0.1:4200",
    ).split(",")
    if origin.strip()
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(cors_allowed_origins),
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Backend-User-Token"],
)
app.add_exception_handler(Exception, global_exception_handler)
user_bearer = HTTPBearer()


@app.post("/wakeup")
async def wakeup() -> JSONResponse:
    return JSONResponse(content={"status": "success", "message": "Service is up"})


@app.post("/aianalytics/monthly-insights", response_model=MonthlyInsightsResponse)
async def generate_monthly_insights(
    request: MonthlyInsightsRequest,
    credentials: HTTPAuthorizationCredentials = Depends(user_bearer),
    backend_user_token: str = Header(alias="X-Backend-User-Token"),
) -> MonthlyInsightsResponse:
    configured_api_token = get_settings().api_token
    if not configured_api_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI Analytics authentication is not configured.",
        )
    if not secrets.compare_digest(credentials.credentials, configured_api_token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid AI Analytics token.")

    service = MonthlyInsightsService(MonthlyInsightsAgent(PromptService()))
    return await service.generate(request, backend_user_token)


@app.post("/aianalytics/purchase-plan", response_model=PurchasePlanResponse)
async def generate_purchase_plan(
    request: PurchasePlanRequest,
    credentials: HTTPAuthorizationCredentials = Depends(user_bearer),
    backend_user_token: str = Header(alias="X-Backend-User-Token"),
) -> PurchasePlanResponse:
    configured_api_token = get_settings().api_token
    if not configured_api_token:
        raise HTTPException(status_code=503, detail="AI Analytics authentication is not configured.")
    if not secrets.compare_digest(credentials.credentials, configured_api_token):
        raise HTTPException(status_code=401, detail="Invalid AI Analytics token.")
    return await PurchasePlanningService().generate(request, backend_user_token)
