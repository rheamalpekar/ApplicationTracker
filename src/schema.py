from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str | list[str] | int | None
    evidence_quote: str
    confidence: float = Field(ge=0, le=1)

class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relevant: bool
    multiple_jobs: bool
    company: Evidence
    role_title: Evidence
    location: Evidence
    deadline: Evidence
    pay: Evidence
    url: Evidence
    visa_sponsorship: Evidence
    qualifications: Evidence
    tech_stack: Evidence

FIELDS = tuple(k for k in Extraction.model_fields if k not in ("relevant", "multiple_jobs"))
CRITICAL = ("company", "role_title", "visa_sponsorship", "qualifications")

def legacy(fields):
    result = {k: v["value"] for k,v in fields.items()}
    result["role"] = result.pop("role_title", None) or ""
    result["requirements"] = result.pop("qualifications", None) or []
    if isinstance(result["requirements"], list):
        result["requirements"] = "\n".join(result["requirements"])
    return {k: (v if v is not None else "") for k,v in result.items()}
