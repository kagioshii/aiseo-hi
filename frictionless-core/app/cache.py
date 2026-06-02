import uuid
import json
from typing import Dict, Any, List, Optional

from pymilvus import MilvusClient
from pinecone import Pinecone
from qdrant_client import QdrantClient
from qdrant_client.http.models import PointStruct, Filter, FieldCondition, MatchValue

class AdvancedSemanticCache:
    """
    Hybrid Dynamic Vector Cache Layer.
    Communicates with Zilliz Cloud, Pinecone, or Qdrant based on tenant configurations.
    """

    def __init__(self, tenant_config: Dict[str, Any]):
        self.config = tenant_config
        self.active_db = self.config.get("active_vector_db")
        self.collection_name = "semantic_cache"
        self.zilliz_client = None
        self.pinecone_client = None
        self.pinecone_index = None
        self.qdrant_client = None

        if self.active_db == "zilliz":
            conn_raw = self.config.get("zilliz_connection")
            if not conn_raw:
                raise ValueError("Zilliz connection details missing for active tenant.")
            conn_data = json.loads(conn_raw)
            self.zilliz_client = MilvusClient(
                uri=conn_data.get("uri"),
                token=conn_data.get("token"),
                timeout=10.0
            )

        elif self.active_db == "pinecone":
            conn_raw = self.config.get("pinecone_connection")
            if not conn_raw:
                raise ValueError("Pinecone connection details missing for active tenant.")
            conn_data = json.loads(conn_raw)
            self.pinecone_client = Pinecone(
                api_key=conn_data.get("api_key")
            )
            host = conn_data.get("host")
            if host:
                self.pinecone_index = self.pinecone_client.Index(host=host)
            else:
                self.pinecone_index = self.pinecone_client.Index(name=conn_data.get("index_name", "semantic-cache"))

        elif self.active_db == "qdrant":
            conn_raw = self.config.get("qdrant_connection")
            if not conn_raw:
                raise ValueError("Qdrant connection details missing for active tenant.")
            conn_data = json.loads(conn_raw)
            self.qdrant_client = QdrantClient(
                url=conn_data.get("url"),
                api_key=conn_data.get("api_key"),
                timeout=10.0
            )

    def _query_zilliz(self, user_id: str, embedding: List[float], threshold: float) -> Optional[Dict[str, Any]]:
        search_params = {
            "metric_type": "COSINE",
            "params": {"nprobe": 10}
        }
        filter_expr = f'user_id == "{user_id}"'
        
        results = self.zilliz_client.search(
            collection_name=self.collection_name,
            data=[embedding],
            filter=filter_expr,
            limit=1,
            output_fields=["query_text", "payload_text", "user_id"],
            search_params=search_params,
            timeout=10.0
        )
        
        if not results or not results[0]:
            return None
            
        top_match = results[0][0]
        score = top_match.get("distance", 0.0)
        
        if score >= threshold:
            return {
                "id": str(top_match.get("id")),
                "score": score,
                "query_text": top_match.get("entity", {}).get("query_text", ""),
                "payload_text": top_match.get("entity", {}).get("payload_text", ""),
                "user_id": top_match.get("entity", {}).get("user_id", user_id)
            }
        return None

    def _query_pinecone(self, user_id: str, embedding: List[float], threshold: float) -> Optional[Dict[str, Any]]:
        response = self.pinecone_index.query(
            vector=embedding,
            filter={
                "user_id": {"$eq": user_id}
            },
            top_k=1,
            include_metadata=True
        )
        
        if not response or not response.matches:
            return None
            
        top_match = response.matches[0]
        score = top_match.score
        
        if score >= threshold:
            metadata = top_match.metadata or {}
            return {
                "id": top_match.id,
                "score": score,
                "query_text": metadata.get("query_text", ""),
                "payload_text": metadata.get("payload_text", ""),
                "user_id": metadata.get("user_id", user_id)
            }
        return None

    def _query_qdrant(self, user_id: str, embedding: List[float], threshold: float) -> Optional[Dict[str, Any]]:
        search_filter = Filter(
            must=[
                FieldCondition(
                    key="user_id",
                    match=MatchValue(value=user_id)
                )
            ]
        )
        
        results = self.qdrant_client.search(
            collection_name=self.collection_name,
            query_vector=embedding,
            query_filter=search_filter,
            limit=1,
            with_payload=True,
            with_vectors=False,
            score_threshold=threshold,
            timeout=10.0
        )
        
        if not results:
            return None
            
        top_match = results[0]
        
        return {
            "id": str(top_match.id),
            "score": top_match.score,
            "query_text": top_match.payload.get("query_text", ""),
            "payload_text": top_match.payload.get("payload_text", ""),
            "user_id": top_match.payload.get("user_id", user_id)
        }

    def _write_zilliz(self, user_id: str, query_text: str, payload_text: str, embedding: List[float]) -> str:
        record_id = str(uuid.uuid4())
        data_block = {
            "id": record_id,
            "user_id": user_id,
            "query_text": query_text,
            "payload_text": payload_text,
            "vector": embedding
        }
        
        self.zilliz_client.insert(
            collection_name=self.collection_name,
            data=[data_block]
        )
        return record_id

    def _write_pinecone(self, user_id: str, query_text: str, payload_text: str, embedding: List[float]) -> str:
        record_id = str(uuid.uuid4())
        vectors = [
            {
                "id": record_id,
                "values": embedding,
                "metadata": {
                    "user_id": user_id,
                    "query_text": query_text,
                    "payload_text": payload_text
                }
            }
        ]
        
        self.pinecone_index.upsert(vectors=vectors)
        return record_id

    def _write_qdrant(self, user_id: str, query_text: str, payload_text: str, embedding: List[float]) -> str:
        record_id = str(uuid.uuid4())
        point = PointStruct(
            id=record_id,
            vector=embedding,
            payload={
                "user_id": user_id,
                "query_text": query_text,
                "payload_text": payload_text
            }
        )
        
        self.qdrant_client.upsert(
            collection_name=self.collection_name,
            points=[point],
            wait=True
        )
        return record_id

    def lookup_cache(self, user_id: str, embedding: List[float], threshold: float = 0.92) -> Optional[Dict[str, Any]]:
        """
        Master method that automatically routes the request to the correct internal engine depending on the tenant state.
        """
        if self.active_db == "zilliz":
            return self._query_zilliz(user_id=user_id, embedding=embedding, threshold=threshold)
        elif self.active_db == "pinecone":
            return self._query_pinecone(user_id=user_id, embedding=embedding, threshold=threshold)
        elif self.active_db == "qdrant":
            return self._query_qdrant(user_id=user_id, embedding=embedding, threshold=threshold)
        else:
            raise ValueError(f"Unsupported or inactive vector database configuration: {self.active_db}")

    def write_cache(self, user_id: str, query_text: str, payload_text: str, embedding: List[float]) -> str:
        """
        Master write method to store the generated Markdown text payload alongside its query text metadata.
        """
        if self.active_db == "zilliz":
            return self._write_zilliz(user_id=user_id, query_text=query_text, payload_text=payload_text, embedding=embedding)
        elif self.active_db == "pinecone":
            return self._write_pinecone(user_id=user_id, query_text=query_text, payload_text=payload_text, embedding=embedding)
        elif self.active_db == "qdrant":
            return self._write_qdrant(user_id=user_id, query_text=query_text, payload_text=payload_text, embedding=embedding)
        else:
            raise ValueError(f"Unsupported or inactive vector database configuration: {self.active_db}")
