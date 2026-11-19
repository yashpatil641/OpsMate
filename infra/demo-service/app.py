from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI(title="OpsMate Demo Telemetry Target", version="0.1.0")


@app.get("/health")
async def root_health() -> dict[str, str]:
    return {"status": "healthy", "service": "demo-service"}


@app.get("/health/payment")
async def payment_health() -> JSONResponse:
    # Deterministic degraded state reflecting connection-pool saturation in demo scenario
    return JSONResponse(
        status_code=200,
        content={
            "status": "degraded",
            "service": "payment",
            "detail": "PostgreSQL connection pool saturation (20/20 active); checkout 500 error rate elevated",
            "checks": {"database_pool": "saturated", "http_listener": "up"},
        },
    )


@app.get("/health/auth")
async def auth_health() -> dict[str, object]:
    return {
        "status": "healthy",
        "service": "auth",
        "detail": "Token verification and session store healthy",
    }


@app.get("/health/notification")
async def notification_health() -> dict[str, object]:
    return {
        "status": "healthy",
        "service": "notification",
        "detail": "Outbound email/webhook worker healthy",
    }
