import asyncio
import logging
import json
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from pydantic import ValidationError

from app.classifier.engine import classifier
from app.models import (
    ClipboardEntry,
    ClipSyncMessage,
    ContentType,
    ClipCategory,
)
from app.services.elasticsearch import es_service
from app.services.ws_manager import manager

logger = logging.getLogger(__name__)
router = APIRouter()


def safe_decode_bytes(raw_bytes: bytes) -> str | None:
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        pass

    for encoding in ["gbk", "gb18030", "latin-1", "cp1252"]:
        try:
            decoded = raw_bytes.decode(encoding)
            return decoded
        except UnicodeDecodeError:
            continue

    try:
        return raw_bytes.decode("utf-8", errors="replace")
    except Exception:
        return None


@router.websocket("/ws/{user_id}/{device_id}")
async def websocket_endpoint(
    websocket: WebSocket, user_id: str, device_id: str
):
    await manager.connect(websocket, user_id, device_id)

    heartbeat_task = asyncio.create_task(
        _heartbeat_loop(user_id, device_id)
    )

    try:
        while True:
            try:
                raw_bytes = await websocket.receive_bytes()
            except Exception as recv_err:
                if isinstance(recv_err, WebSocketDisconnect):
                    raise
                logger.warning(
                    "Receive error from %s/%s: %s",
                    user_id, device_id, recv_err
                )
                continue

            raw_text = safe_decode_bytes(raw_bytes)
            if raw_text is None:
                logger.warning(
                    "Failed to decode message from %s/%s",
                    user_id, device_id
                )
                try:
                    await websocket.send_json({
                        "action": "error",
                        "message": "Invalid encoding",
                    })
                except Exception:
                    pass
                continue

            try:
                data = ClipSyncMessage.model_validate_json(raw_text)
            except (json.JSONDecodeError, ValidationError) as e:
                logger.warning(
                    "Invalid message from %s/%s: %s",
                    user_id, device_id, e
                )
                try:
                    await websocket.send_json({
                        "action": "error",
                        "message": "Invalid message format",
                    })
                except Exception:
                    pass
                continue

            if data.action == "heartbeat":
                await websocket.send_json({
                    "action": "heartbeat_ack",
                    "timestamp": datetime.utcnow().isoformat(),
                })
                continue

            if data.action == "sync":
                try:
                    categories = classifier.classify(data.content, data.content_type.value)
                    metadata = classifier.extract_metadata(data.content, data.content_type.value)
                    metadata.update(data.metadata or {})

                    entry = ClipboardEntry(
                        user_id=data.user_id,
                        device_id=data.device_id,
                        content_type=data.content_type,
                        content=data.content,
                        categories=categories,
                        metadata=metadata,
                    )

                    entry_id = await es_service.index_entry(entry)

                    broadcast_msg = {
                        "action": "clip_update",
                        "entry_id": entry_id,
                        "user_id": data.user_id,
                        "device_id": data.device_id,
                        "content_type": data.content_type.value,
                        "categories": [c.value for c in categories],
                        "metadata": metadata,
                        "created_at": entry.created_at.isoformat(),
                    }

                    if data.content_type == ContentType.TEXT:
                        broadcast_msg["content"] = data.content

                    await manager.broadcast_to_user(
                        user_id, broadcast_msg, exclude_device=device_id
                    )

                    try:
                        await websocket.send_json({
                            "action": "sync_ack",
                            "entry_id": entry_id,
                            "categories": [c.value for c in categories],
                            "status": "indexed",
                        })
                    except Exception as send_err:
                        logger.debug(
                            "Failed to send sync_ack to %s/%s: %s",
                            user_id, device_id, send_err
                        )

                except Exception as proc_err:
                    logger.error(
                        "Failed to process sync from %s/%s: %s",
                        user_id, device_id, proc_err
                    )
                    try:
                        await websocket.send_json({
                            "action": "error",
                            "message": "Failed to process content",
                        })
                    except Exception:
                        pass
                    continue

    except WebSocketDisconnect:
        heartbeat_task.cancel()
        await manager.disconnect(user_id, device_id)
        logger.info("User %s device %s disconnected", user_id, device_id)
    except Exception as e:
        heartbeat_task.cancel()
        await manager.disconnect(user_id, device_id)
        logger.error("WebSocket error for %s/%s: %s", user_id, device_id, e)


async def _heartbeat_loop(user_id: str, device_id: str):
    from app.config import settings

    while True:
        try:
            await asyncio.sleep(settings.ws_heartbeat_interval)
            await manager.send_heartbeat(user_id, device_id)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.debug(
                "Heartbeat error for %s/%s: %s",
                user_id, device_id, e
            )
