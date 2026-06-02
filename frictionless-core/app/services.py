import logging
import json
from typing import Dict, Any

import httpx

logger = logging.getLogger(__name__)

class ResearchOrchestrator:
    """
    Resilient Scrape & External Research Orchestrator.
    Handles asynchronous data-fetching with robust fallback mechanisms.
    """
    
    def __init__(self, timeout_seconds: float = 15.0):
        self.timeout = timeout_seconds

    async def fetch_landing_page(self, target_url: str, keys: Dict[str, Any]) -> str:
        """
        Attempts to fetch page content using Jina Reader.
        Falls back to Firecrawl Scrape API on failure.
        """
        jina_key = keys.get("jina_api_key")
        firecrawl_key = keys.get("firecrawl_api_key")
        
        # Attempt 1: Jina Reader
        try:
            logger.info(f"Attempting to fetch {target_url} via Jina Reader.")
            jina_headers = {}
            if jina_key:
                jina_headers["Authorization"] = f"Bearer {jina_key}"
                
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                jina_url = f"https://r.jina.ai/{target_url}"
                jina_response = await client.get(jina_url, headers=jina_headers)
                jina_response.raise_for_status()
                
                # Check for Jina specific error responses within a 200 OK
                # Sometimes Jina returns text with an error message instead of failing HTTP status
                response_text = jina_response.text
                if "Failed to fetch" in response_text or "Something went wrong" in response_text:
                    raise ValueError(f"Jina Reader returned an internal error message: {response_text[:100]}...")

                logger.info(f"Successfully fetched {target_url} via Jina Reader.")
                return response_text
                
        except httpx.HTTPStatusError as e:
            logger.warning(f"Jina Reader HTTP error for {target_url}: {e.response.status_code} - {e.response.text}")
        except httpx.RequestError as e:
            logger.warning(f"Jina Reader request failed for {target_url}: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error with Jina Reader for {target_url}: {str(e)}")

        # Fallback: Firecrawl
        try:
            logger.info(f"Falling back to Firecrawl Scrape API for {target_url}.")
            if not firecrawl_key:
                raise ValueError("Firecrawl API key not provided for fallback.")
                
            firecrawl_headers = {
                "Authorization": f"Bearer {firecrawl_key}",
                "Content-Type": "application/json"
            }
            firecrawl_payload = {
                "url": target_url,
                "formats": ["markdown"]
            }
            
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                firecrawl_url = "https://api.firecrawl.dev/v1/scrape"
                firecrawl_response = await client.post(
                    firecrawl_url, 
                    headers=firecrawl_headers,
                    json=firecrawl_payload
                )
                firecrawl_response.raise_for_status()
                data = firecrawl_response.json()
                
                if data.get("success") is True and "data" in data and "markdown" in data["data"]:
                    logger.info(f"Successfully fetched {target_url} via Firecrawl Scrape API.")
                    return data["data"]["markdown"]
                else:
                    error_msg = data.get("error", "Unknown Firecrawl structure error.")
                    raise RuntimeError(f"Firecrawl returned failure or missing markdown payload: {error_msg}")
                    
        except httpx.HTTPStatusError as e:
            logger.error(f"Firecrawl API HTTP error for {target_url}: {e.response.status_code} - {e.response.text}")
            raise RuntimeError(f"All scrape attempts failed. Firecrawl HTTP status: {e.response.status_code}") from e
        except httpx.RequestError as e:
            logger.error(f"Firecrawl API request failed for {target_url}: {str(e)}")
            raise RuntimeError(f"All scrape attempts failed. Firecrawl request error: {str(e)}") from e
        except Exception as e:
            logger.error(f"Unexpected error with Firecrawl API for {target_url}: {str(e)}")
            raise RuntimeError(f"All scrape attempts failed due to unexpected error: {str(e)}") from e

    async def run_competitor_keyword_matrix(self, domain: str, keys: Dict[str, Any]) -> dict:
        """
        Executes a live analytical query via Tavily AI.
        Falls back to structured search query via Serper API on failure.
        """
        tavily_key = keys.get("tavily_api_key")
        serper_key = keys.get("serper_api_key")
        
        query = f"competitor keyword matrix analysis for domain: {domain}"
        
        # Attempt 1: Tavily AI
        try:
            logger.info(f"Attempting to search keywords for {domain} via Tavily AI.")
            if not tavily_key:
                raise ValueError("Tavily API key not provided.")
                
            tavily_headers = {
                "Content-Type": "application/json"
            }
            tavily_payload = {
                "api_key": tavily_key,
                "query": query,
                "search_depth": "advanced",
                "include_answer": True,
                "include_raw_content": False,
                "max_results": 10
            }
            
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                tavily_url = "https://api.tavily.com/search"
                tavily_response = await client.post(
                    tavily_url,
                    headers=tavily_headers,
                    json=tavily_payload
                )
                tavily_response.raise_for_status()
                data = tavily_response.json()
                logger.info(f"Successfully retrieved matrix for {domain} via Tavily AI.")
                
                return {
                    "source": "tavily",
                    "answer": data.get("answer", ""),
                    "results": data.get("results", [])
                }
                
        except httpx.HTTPStatusError as e:
            logger.warning(f"Tavily AI HTTP error for {domain}: {e.response.status_code} - {e.response.text}")
        except httpx.RequestError as e:
            logger.warning(f"Tavily AI request failed for {domain}: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error with Tavily AI for {domain}: {str(e)}")

        # Fallback: Serper API
        try:
            logger.info(f"Falling back to Serper API search for {domain}.")
            if not serper_key:
                raise ValueError("Serper API key not provided for fallback.")
                
            serper_headers = {
                "X-API-KEY": serper_key,
                "Content-Type": "application/json"
            }
            serper_payload = {
                "q": query,
                "num": 10
            }
            
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                serper_url = "https://google.serper.dev/search"
                serper_response = await client.post(
                    serper_url,
                    headers=serper_headers,
                    json=serper_payload
                )
                serper_response.raise_for_status()
                data = serper_response.json()
                logger.info(f"Successfully retrieved matrix for {domain} via Serper API.")
                
                return {
                    "source": "serper",
                    "answer": "", # Serper organic results don't contain a synthesized answer
                    "results": data.get("organic", [])
                }
                
        except httpx.HTTPStatusError as e:
            logger.error(f"Serper API HTTP error for {domain}: {e.response.status_code} - {e.response.text}")
            raise RuntimeError(f"All matrix search attempts failed. Serper HTTP status: {e.response.status_code}") from e
        except httpx.RequestError as e:
            logger.error(f"Serper API request failed for {domain}: {str(e)}")
            raise RuntimeError(f"All matrix search attempts failed. Serper request error: {str(e)}") from e
        except Exception as e:
            logger.error(f"Unexpected error with Serper API for {domain}: {str(e)}")
            raise RuntimeError(f"All matrix search attempts failed due to unexpected error: {str(e)}") from e
