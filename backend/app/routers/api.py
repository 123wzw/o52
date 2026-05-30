import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.models import ClipCategory, ContentType
from app.services.elasticsearch import es_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/clips", tags=["clips"])


@router.get("/search")
async def search_clips(
    user_id: str = Query(..., description="User ID"),
    q: Optional[str] = Query(None, description="Search query"),
    categories: Optional[str] = Query(None, description="Comma-separated categories"),
    content_type: Optional[str] = Query(None, description="Content type filter"),
    from_: int = Query(0, alias="from", ge=0),
    size: int = Query(20, ge=1, le=100),
):
    cat_list = None
    if categories:
        try:
            cat_list = [ClipCategory(c.strip()) for c in categories.split(",")]
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid category: {e}")

    if content_type:
        try:
            content_type = ContentType(content_type)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid content type: {e}")

    try:
        result = await es_service.search(
            user_id=user_id,
            query=q,
            categories=cat_list,
            content_type=content_type,
            from_=from_,
            size=size,
        )
        return result
    except Exception as e:
        logger.error("Search failed: %s", e)
        raise HTTPException(status_code=500, detail="Search failed")


@router.delete("/{entry_id}")
async def delete_clip(entry_id: str, user_id: str = Query(...)):
    success = await es_service.delete_entry(entry_id, user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Entry not found or not authorized")
    return {"status": "deleted", "entry_id": entry_id}


@router.get("/stats")
async def get_stats(user_id: str = Query(...)):
    try:
        stats = await es_service.get_stats(user_id)
        return stats
    except Exception as e:
        logger.error("Stats failed: %s", e)
        raise HTTPException(status_code=500, detail="Failed to get stats")
