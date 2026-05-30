import json
import logging
from datetime import datetime
from typing import Optional
from uuid import uuid4

from elasticsearch import AsyncElasticsearch, NotFoundError

from app.config import settings
from app.models import ClipboardEntry, ClipCategory

logger = logging.getLogger(__name__)


class ElasticsearchService:
    def __init__(self):
        self.client: Optional[AsyncElasticsearch] = None
        self.index = settings.elasticsearch_index

    async def connect(self):
        self.client = AsyncElasticsearch(
            hosts=[settings.elasticsearch_url],
            request_timeout=30,
            max_retries=3,
            retry_on_timeout=True,
        )
        await self._ensure_index()
        logger.info("Connected to Elasticsearch at %s", settings.elasticsearch_url)

    async def close(self):
        if self.client:
            await self.client.close()

    async def _ensure_index(self):
        exists = await self.client.indices.exists(index=self.index)
        if not exists:
            mapping = {
                "mappings": {
                    "properties": {
                        "id": {"type": "keyword"},
                        "user_id": {"type": "keyword"},
                        "device_id": {"type": "keyword"},
                        "content_type": {"type": "keyword"},
                        "content": {
                            "type": "text",
                            "analyzer": "standard",
                            "fields": {
                                "keyword": {"type": "keyword"},
                                "ngram": {
                                    "type": "text",
                                    "analyzer": "ngram_analyzer",
                                },
                            },
                        },
                        "categories": {"type": "keyword"},
                        "metadata": {"type": "object", "enabled": True},
                        "created_at": {"type": "date"},
                    }
                },
                "settings": {
                    "number_of_shards": 1,
                    "number_of_replicas": 0,
                    "analysis": {
                        "analyzer": {
                            "ngram_analyzer": {
                                "type": "custom",
                                "tokenizer": "ngram_tokenizer",
                                "filter": ["lowercase"],
                            }
                        },
                        "tokenizer": {
                            "ngram_tokenizer": {
                                "type": "ngram",
                                "min_gram": 2,
                                "max_gram": 3,
                            }
                        },
                    },
                },
            }
            await self.client.indices.create(index=self.index, body=mapping)
            logger.info("Created Elasticsearch index: %s", self.index)

    async def index_entry(self, entry: ClipboardEntry) -> str:
        if not entry.id:
            entry.id = str(uuid4())

        doc = entry.model_dump(mode="json")
        doc["created_at"] = entry.created_at.isoformat()

        await self.client.index(
            index=self.index,
            id=entry.id,
            body=doc,
            refresh="wait_for",
        )
        logger.debug("Indexed entry %s for user %s", entry.id, entry.user_id)
        return entry.id

    async def search(
        self,
        user_id: str,
        query: Optional[str] = None,
        categories: Optional[list[ClipCategory]] = None,
        content_type: Optional[str] = None,
        from_: int = 0,
        size: int = 20,
    ) -> dict:
        must = [{"term": {"user_id": user_id}}]

        if query:
            must.append(
                {
                    "multi_match": {
                        "query": query,
                        "fields": ["content", "content.ngram"],
                        "fuzziness": "AUTO",
                    }
                }
            )

        if categories:
            must.append({"terms": {"categories": [c.value for c in categories]}})

        if content_type:
            must.append({"term": {"content_type": content_type}})

        body = {
            "query": {"bool": {"must": must}},
            "sort": [{"created_at": {"order": "desc"}}],
            "from": from_,
            "size": size,
            "highlight": {
                "fields": {
                    "content": {},
                    "content.ngram": {},
                }
            },
        }

        result = await self.client.search(index=self.index, body=body)
        hits = result["hits"]["hits"]

        entries = []
        for hit in hits:
            source = hit["_source"]
            entry = ClipboardEntry(**source)
            if "highlight" in hit:
                entry.metadata["highlights"] = hit["highlight"]
            entries.append(entry)

        return {
            "total": result["hits"]["total"]["value"],
            "entries": entries,
        }

    async def delete_entry(self, entry_id: str, user_id: str) -> bool:
        try:
            doc = await self.client.get(index=self.index, id=entry_id)
            if doc["_source"].get("user_id") != user_id:
                return False
            await self.client.delete(index=self.index, id=entry_id, refresh="wait_for")
            return True
        except NotFoundError:
            return False

    async def get_stats(self, user_id: str) -> dict:
        body = {
            "query": {"term": {"user_id": user_id}},
            "size": 0,
            "aggs": {
                "by_category": {"terms": {"field": "categories", "size": 20}},
                "by_content_type": {"terms": {"field": "content_type"}},
                "by_date": {
                    "date_histogram": {
                        "field": "created_at",
                        "calendar_interval": "day",
                        "sort": {"_key": "desc"},
                        "size": 30,
                    }
                },
            },
        }

        result = await self.client.search(index=self.index, body=body)
        return result.get("aggregations", {})


es_service = ElasticsearchService()
