from fastapi import FastAPI
from pydantic import BaseModel
from ..infrastructure.container import get_container
from ..teams_bot.webhook import router as teams_router
import structlog

logger = structlog.get_logger()

app = FastAPI(title="Agent Atlas API", version="1.0.0")

# Mount Teams webhook router (handles Graph subscription validation + notifications)
app.include_router(teams_router)


class QueryRequest(BaseModel):
    question: str


class QueryResponse(BaseModel):
    answer: str
    confidence: float
    decision: str
    chunks_used: int


@app.get("/health")
async def health():
    try:
        container = get_container()
        vector_count = await container.vector_store().count()
        return {
            "status": "ok",
            "vectors": vector_count,
            "model": container.settings.openai_model,
            "embedder": container.settings.embedder_type,
        }
    except Exception as e:
        return {"status": "degraded", "error": str(e)}


@app.post("/ingest")
async def trigger_ingest(full_refresh: bool = True):
    """Manually trigger RAG ingestion."""
    container = get_container()
    result = await container.ingest_use_case().execute(full_refresh=full_refresh)
    return {"status": "success", **result}


@app.post("/query", response_model=QueryResponse)
async def query(req: QueryRequest):
    container = get_container()
    answer, confidence, chunks = await container.query_rag_use_case().execute(req.question)
    router = container.route_message_use_case()
    result = router.execute(req.question, answer, confidence, chunks)
    return QueryResponse(
        answer=answer,
        confidence=confidence,
        decision=result.decision.value,
        chunks_used=len(chunks),
    )
