import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, Any, Optional

from sqlalchemy import Column, String, Boolean, DateTime, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import declarative_base

from .config import CredentialProtector

Base = declarative_base()

class VectorDBProvider(str, Enum):
    ZILLIZ = "zilliz"
    PINECONE = "pinecone"
    QDRANT = "qdrant"

class LLMProvider(str, Enum):
    GROQ = "groq"
    NVIDIA = "nvidia"

class TenantCredentials(Base):
    """Encrypted storage model for multi-user API endpoint keys."""
    __tablename__ = 'tenant_credentials'

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(255), index=True, nullable=False, unique=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    active_vector_db = Column(String(50), nullable=True) # Stores Enum values
    active_llm_provider = Column(String(50), nullable=True)

    # API Keys
    groq_api_key = Column(String(1024), nullable=True)
    nvidia_api_key = Column(String(1024), nullable=True)
    tavily_api_key = Column(String(1024), nullable=True)
    serper_api_key = Column(String(1024), nullable=True)
    jina_api_key = Column(String(1024), nullable=True)
    firecrawl_api_key = Column(String(1024), nullable=True)

    # Payloads
    zilliz_connection = Column(String(2048), nullable=True)
    pinecone_connection = Column(String(2048), nullable=True)
    qdrant_connection = Column(String(2048), nullable=True)

class TenantConfigService:
    """Repository service handling decryption and mapping of tenant states."""
    
    def __init__(self, db_session: AsyncSession, protector: CredentialProtector):
        self.db_session = db_session
        self.protector = protector

    async def get_clean_credentials(self, user_id: str) -> Dict[str, Any]:
        result_dict: Dict[str, Any] = {}
        try:
            stmt = select(TenantCredentials).where(
                TenantCredentials.user_id == user_id,
                TenantCredentials.is_active == True
            )
            result = await self.db_session.execute(stmt)
            tenant = result.scalar_one_or_none()

            if tenant is None:
                return result_dict

            result_dict["id"] = tenant.id
            result_dict["user_id"] = tenant.user_id
            result_dict["is_active"] = tenant.is_active
            result_dict["created_at"] = tenant.created_at
            
            if tenant.active_vector_db:
                result_dict["active_vector_db"] = tenant.active_vector_db
            if tenant.active_llm_provider:
                result_dict["active_llm_provider"] = tenant.active_llm_provider

            def try_decrypt(val: Optional[str]) -> Optional[str]:
                if val is None:
                    return None
                try:
                    return self.protector.decrypt_key(val)
                except ValueError:
                    return None

            result_dict["groq_api_key"] = try_decrypt(tenant.groq_api_key)
            result_dict["nvidia_api_key"] = try_decrypt(tenant.nvidia_api_key)
            result_dict["tavily_api_key"] = try_decrypt(tenant.tavily_api_key)
            result_dict["serper_api_key"] = try_decrypt(tenant.serper_api_key)
            result_dict["jina_api_key"] = try_decrypt(tenant.jina_api_key)
            result_dict["firecrawl_api_key"] = try_decrypt(tenant.firecrawl_api_key)
            
            result_dict["zilliz_connection"] = try_decrypt(tenant.zilliz_connection)
            result_dict["pinecone_connection"] = try_decrypt(tenant.pinecone_connection)
            result_dict["qdrant_connection"] = try_decrypt(tenant.qdrant_connection)

            return {k: v for k, v in result_dict.items() if v is not None}

        except Exception as e:
            await self.db_session.rollback()
            raise RuntimeError(f"Database error while fetching credentials for {user_id}: {str(e)}")

    async def initialize_or_update_tenant(self, user_id: str, new_data: Dict[str, str]) -> TenantCredentials:
        try:
            stmt = select(TenantCredentials).where(TenantCredentials.user_id == user_id)
            result = await self.db_session.execute(stmt)
            tenant = result.scalar_one_or_none()

            if tenant is None:
                tenant = TenantCredentials(user_id=user_id)
                self.db_session.add(tenant)

            if "active_vector_db" in new_data:
                valid_vdb = [e.value for e in VectorDBProvider]
                if new_data["active_vector_db"] in valid_vdb:
                    tenant.active_vector_db = new_data["active_vector_db"]
            
            if "active_llm_provider" in new_data:
                valid_llms = [e.value for e in LLMProvider]
                if new_data["active_llm_provider"] in valid_llms:
                    tenant.active_llm_provider = new_data["active_llm_provider"]

            encrypted_fields = [
                "groq_api_key", "nvidia_api_key", "tavily_api_key",
                "serper_api_key", "jina_api_key", "firecrawl_api_key",
                "zilliz_connection", "pinecone_connection", "qdrant_connection"
            ]

            for field in encrypted_fields:
                if field in new_data and new_data[field]:
                    encrypted_val = self.protector.encrypt_key(new_data[field])
                    setattr(tenant, field, encrypted_val)

            await self.db_session.commit()
            return tenant
        except Exception as e:
            await self.db_session.rollback()
            raise RuntimeError(f"Database error while updating credentials for {user_id}: {str(e)}")
