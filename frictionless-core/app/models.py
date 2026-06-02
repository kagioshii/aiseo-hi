from pydantic import BaseModel

class AuditRequest(BaseModel):
    target_url: str
    user_id: str
    force_refresh_cache: bool = False
