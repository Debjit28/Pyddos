from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from models.schemas import IpClassification
from services.ip_classifier import classify_ip

router = APIRouter()


class ClassifyRequest(BaseModel):
    ip: str


@router.post("/ip", response_model=IpClassification)
async def classify_ip_endpoint(payload: ClassifyRequest, request: Request):
    try:
        return await classify_ip(payload.ip, request.app.state.http_client)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
