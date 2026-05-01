import asyncio
import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.config import settings

router = APIRouter()


async def sse_generator(job_id: str):
    import redis.asyncio as aioredis

    r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    pubsub = r.pubsub()
    await pubsub.subscribe(f"pipeline:{job_id}")

    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                data = message["data"]
                yield f"data: {data}\n\n"

                # Stop streaming when pipeline signals completion
                try:
                    parsed = json.loads(data)
                    if parsed.get("step") == "done" or parsed.get("status") == "failed":
                        break
                except (json.JSONDecodeError, KeyError):
                    pass
    finally:
        await pubsub.unsubscribe(f"pipeline:{job_id}")
        await pubsub.aclose()
        await r.aclose()


@router.get("/{job_id}")
async def stream_events(job_id: str):
    return StreamingResponse(
        sse_generator(job_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
