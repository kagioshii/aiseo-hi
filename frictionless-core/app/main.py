import os
import json
import logging
import asyncio
from typing import Dict, Any, List
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, HTTPException, Depends

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from .config import CredentialProtector
from .database import TenantConfigService
from .cache import AdvancedSemanticCache
from .services import ResearchOrchestrator
from .models import AuditRequest

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
engine = create_async_engine(DATABASE_URL, echo=False)
async_session_maker = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

app = FastAPI(title="Core AI Automation Workflow Pipeline")

async def get_db_session():
    """Yields an AsyncSession for database operations."""
    async with async_session_maker() as session:
        yield session

async def generate_openai_embedding(text: str, api_key: str, timeout: float = 10.0) -> List[float]:
    """Generates embeddings using a standard OpenAI-compatible embedding endpoint configuration block."""
    url = "https://api.openai.com/v1/embeddings"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "input": text,
        "model": "text-embedding-3-small"
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        if "data" in data and len(data["data"]) > 0 and "embedding" in data["data"][0]:
            return data["data"][0]["embedding"]
        else:
            raise RuntimeError(f"Unexpected OpenAI embedding payload structure: {data}")

async def execute_llm_evaluation(provider: str, keys: Dict[str, Any], prompt_content: str, timeout: float = 45.0) -> str:
    """Routes the raw combined results into an execution payload to Groq or Nvidia Model Hub."""
    headers = {
        "Content-Type": "application/json"
    }
    
    if provider == "groq":
        api_key = keys.get("groq_api_key")
        if not api_key:
            raise ValueError("Groq API key missing in tenant configuration.")
        endpoint = "https://api.groq.com/openai/v1/chat/completions"
        headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": "mixtral-8x7b-32768",
            "messages": [
                {"role": "system", "content": "You are a senior technical evaluator. Provide a structured Markdown evaluation based on the scraped content and competitor matrix."},
                {"role": "user", "content": prompt_content}
            ],
            "temperature": 0.2,
            "max_tokens": 2048
        }
    elif provider == "nvidia":
        api_key = keys.get("nvidia_api_key")
        if not api_key:
            raise ValueError("Nvidia API key missing in tenant configuration.")
        endpoint = "https://integrate.api.nvidia.com/v1/chat/completions"
        headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": "meta/llama3-70b-instruct",
            "messages": [
                {"role": "system", "content": "You are a senior technical evaluator. Provide a structured Markdown evaluation based on the scraped content and competitor matrix."},
                {"role": "user", "content": prompt_content}
            ],
            "temperature": 0.2,
            "max_tokens": 2048
        }
    else:
        raise ValueError(f"Unsupported LLM provider assigned: {provider}")

    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(endpoint, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        
        if "choices" in data and len(data["choices"]) > 0 and "message" in data["choices"][0]:
            return data["choices"][0]["message"].get("content", "")
        else:
            raise RuntimeError(f"Unexpected chat completions payload structure from {provider}: {data}")

@app.post("/api/v1/audit/trigger")
async def trigger_audit(request: AuditRequest, db_session: AsyncSession = Depends(get_db_session)):
    """Central execution worker orchestration logic pipeline."""
    try:
        # a. Call TenantConfigService to gather and decrypt the target user's custom provider API keys and preferences.
        protector = CredentialProtector()
        tenant_service = TenantConfigService(db_session=db_session, protector=protector)
        
        tenant_config = await tenant_service.get_clean_credentials(request.user_id)
        if not tenant_config:
            raise HTTPException(status_code=404, detail=f"No active tenant configuration found for user {request.user_id}.")

        active_llm = tenant_config.get("active_llm_provider")
        if not active_llm:
            raise HTTPException(status_code=400, detail="Tenant configuration is missing an active LLM provider.")
            
        openai_key = os.environ.get("OPENAI_API_KEY", "dummy_default_key_replace_me")
        
        # Determine domain for semantic key and competitor matrix context
        domain = urlparse(request.target_url).netloc
        if not domain:
            domain = request.target_url
            
        query_text = f"Audit and research analysis for URL: {request.target_url}"

        # b. Generate text embeddings of the target query using a standard OpenAI-compatible embedding endpoint configuration block.
        try:
            embedding = await generate_openai_embedding(query_text, openai_key)
        except Exception as e:
            logger.error(f"Failed to generate query embeddings: {e}")
            raise HTTPException(status_code=502, detail=f"Embedding generation failed: {str(e)}")

        semantic_cache = None
        cache_hit_record = None
        
        # Build semantic cache instance only if an active vector DB is configured
        if tenant_config.get("active_vector_db"):
            try:
                semantic_cache = AdvancedSemanticCache(tenant_config)
            except Exception as e:
                logger.warning(f"Failed to initialize AdvancedSemanticCache, continuing without caching: {e}")

        # c. Run the AdvancedSemanticCache lookup logic. If a matching record is hit and force_refresh_cache is false, instantly return the cached JSON results.
        if semantic_cache and not request.force_refresh_cache:
            try:
                cache_hit_record = semantic_cache.lookup_cache(user_id=request.user_id, embedding=embedding, threshold=0.92)
                if cache_hit_record and cache_hit_record.get("payload_text"):
                    logger.info(f"Cache hit found for user {request.user_id} and target {request.target_url}")
                    return {
                        "status": "success",
                        "source": "cache",
                        "target_url": request.target_url,
                        "data": cache_hit_record["payload_text"]
                    }
            except Exception as e:
                logger.warning(f"Semantic cache lookup failed, treating as a cache miss: {e}")

        # d. On a cache miss, concurrently trigger the Phase 3 web extraction framework and competitor search protocols.
        logger.info(f"Executing concurrent web extraction and competitor search for {request.target_url}")
        orchestrator = ResearchOrchestrator(timeout_seconds=15.0)
        
        task_scrape = asyncio.create_task(orchestrator.fetch_landing_page(request.target_url, tenant_config))
        task_competitor = asyncio.create_task(orchestrator.run_competitor_keyword_matrix(domain, tenant_config))
        
        gathered_results = await asyncio.gather(task_scrape, task_competitor, return_exceptions=True)
        
        scrape_result = gathered_results[0]
        competitor_result = gathered_results[1]
        
        if isinstance(scrape_result, Exception):
            logger.error(f"Scrape task failed: {scrape_result}")
            scrape_content = f"Error performing web extraction: {str(scrape_result)}"
        else:
            scrape_content = str(scrape_result)
            
        if isinstance(competitor_result, Exception):
            logger.error(f"Competitor task failed: {competitor_result}")
            competitor_content = f"Error performing competitor analysis: {str(competitor_result)}"
        else:
            competitor_content = json.dumps(competitor_result, indent=2)

        prompt_payload = (
            f"TARGET URL: {request.target_url}\n\n"
            f"=== SCRAPED PAGE CONTENT ===\n{scrape_content}\n\n"
            f"=== COMPETITOR KEYWORD MATRIX ===\n{competitor_content}\n\n"
            "Based on the above context, provide a detailed, structured operational Markdown audit of the page's positioning and technical content density."
        )

        # e. Route the raw combined results into an execution payload to be sent to either Groq API or Nvidia Model Hub.
        logger.info(f"Dispatching combined payload to {active_llm} for Markdown evaluation.")
        try:
            evaluation_markdown = await execute_llm_evaluation(active_llm, tenant_config, prompt_payload)
        except Exception as e:
            logger.error(f"LLM execution failed: {e}")
            raise HTTPException(status_code=502, detail=f"LLM Provider execution failed: {str(e)}")

        # f. Serialize the model's structural Markdown evaluation, write it back to the active user vector cache index, and return the response to the caller.
        if semantic_cache:
            try:
                semantic_cache.write_cache(
                    user_id=request.user_id,
                    query_text=query_text,
                    payload_text=evaluation_markdown,
                    embedding=embedding
                )
                logger.info(f"Successfully wrote evaluation back to semantic cache for user {request.user_id}.")
            except Exception as e:
                logger.warning(f"Failed to write resulting evaluation to semantic cache: {e}")

        return {
            "status": "success",
            "source": active_llm,
            "target_url": request.target_url,
            "data": evaluation_markdown
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Unexpected pipeline orchestration failure: {e}")
        raise HTTPException(status_code=500, detail=f"An unexpected orchestration error occurred in the execution pipeline: {str(e)}")
