"""
AgroSentinel - FastAPI Web API Application Gateway

This file defines the main web service interface. It exposes endpoints for uploading 
tomato leaf photographs alongside location coordinates.

Important Workflow Design:
Every request passing through `/api/diagnose` must:
1. Validate rate limits using `core/security.py -> check_rate_limit`.
2. Inspect the uploaded image file size and MIME type using `core/security.py -> validate_uploaded_image`.
3. Check and sanitize geographic coordinate ranges using `core/security.py -> sanitize_location_coordinates`.
4. Only after these guards approve, trigger `agents/orchestrator.py -> Orchestrator -> execute_workflow`.
"""

import os
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import httpx
from dotenv import load_dotenv

# Load environment configuration
load_dotenv()

# Import validation and execution components
from core.security import validate_uploaded_image, sanitize_location_coordinates, check_rate_limit
from agents.orchestrator import Orchestrator

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize shared httpx.AsyncClient instances on startup
    import mcp_server.tools.weather as weather
    import mcp_server.tools.soil as soil
    import agents.conditions_agent as conditions_agent
    from contextlib import AsyncExitStack

    async with AsyncExitStack() as stack:
        # Register httpx clients so they are closed on exit (shutdown)
        weather.http_client = await stack.enter_async_context(
            httpx.AsyncClient(timeout=weather._TIMEOUT)
        )
        soil.http_client = await stack.enter_async_context(
            httpx.AsyncClient(timeout=soil._TIMEOUT)
        )

        # Start the persistent MCP client session (subprocess + stdio)
        await conditions_agent.connect()
        # Register conditions_agent.disconnect callback so it runs on exit (shutdown)
        stack.push_async_callback(conditions_agent.disconnect)

        yield


app = FastAPI(
    title="AgroSentinel API",
    description="Multi-agent agricultural diagnostic gateway for tomato smallholders.",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS for the local frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust in production configurations
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend static files
_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if _FRONTEND_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")

@app.get("/", include_in_schema=False)
async def serve_frontend():
    """Serve the frontend index.html at the root path."""
    index_path = _FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path), media_type="text/html")
    return JSONResponse({"detail": "Frontend not found"}, status_code=404)

@app.get("/health", status_code=status.HTTP_200_OK)
def health_check():
    """
    Service health probe endpoint.
    """
    return {"status": "healthy", "service": "agrosentinel-api"}


@app.post("/api/diagnose")
async def diagnose_crop(
    request: Request,
    image: UploadFile = File(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    farmer_id: str = Form(...)
):
    """
    Uploads a tomato plant image and retrieves diagnostic results.
    
    Security Guards:
    - Enforces rate limiting per IP address.
    - Validates image payload constraints (maximum size, permitted MIME types).
    - Validates latitude and longitude ranges.
    
    Args:
        request (Request): FastAPI request context (for client IP evaluation).
        image (UploadFile): Photographic payload of the tomato plant.
        latitude (float): GPS latitude of the farm.
        longitude (float): GPS longitude of the farm.
        farmer_id (str): Unique policyholder/farmer ID.
        
    Returns:
        JSONResponse: Combined diagnosis, environmental risk report, advisory text,
                      and structured insurance claim draft if eligible.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"

    # 1. Rate Limiting Check
    if not check_rate_limit(client_ip):
        logger.warning(f"Rate limit exceeded for client: {client_ip}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again later."
        )

    # 2. Upload file verification
    try:
        image_bytes = await image.read()
        validate_uploaded_image(image_bytes, image.content_type or "", client_ip=client_ip)
    except ValueError as val_err:
        logger.error(f"Image validation failed: {str(val_err)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err)
        )

    # 3. Location boundaries check
    try:
        sanitized_lat, sanitized_lon = sanitize_location_coordinates(latitude, longitude, client_ip=client_ip)
    except ValueError as coord_err:
        logger.error(f"GPS validation failed: {str(coord_err)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(coord_err)
        )

    # 4. Invoke Multi-Agent Coordination Pipeline
    try:
        orchestrator = Orchestrator()
        result = await orchestrator.execute_workflow(
            image_bytes=image_bytes,
            content_type=image.content_type or "",
            latitude=sanitized_lat,
            longitude=sanitized_lon,
            farmer_id=farmer_id
        )
        return JSONResponse(content={"status": "success", "data": result})
    except Exception as exc:
        logger.exception("An unexpected error occurred in the agent orchestration layer.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while processing your request. Please try again later."
        )


if __name__ == "__main__":
    import uvicorn
    # Load settings from environment defaults
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8080))
    uvicorn.run("api.main:app", host=host, port=port, reload=True)
