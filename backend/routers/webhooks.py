from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session, select
import base64
import binascii
import hashlib
import hmac
import os
import uuid
import json
import time
from database import get_session
from models import AsyncJob

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])

SIGNATURE_TOLERANCE_SECONDS = 5 * 60


async def verify_replicate_signature(request: Request) -> bytes:
    """Return the raw body if it carries a valid, recent Replicate signature.

    https://replicate.com/docs/topics/webhooks/verify-webhook
    """
    secret = os.getenv("REPLICATE_WEBHOOK_SIGNING_SECRET")
    if not secret:
        print("Replicate webhook rejected: REPLICATE_WEBHOOK_SIGNING_SECRET is not configured")
        raise HTTPException(status_code=503, detail="Webhook not configured")

    webhook_id = request.headers.get("webhook-id")
    timestamp = request.headers.get("webhook-timestamp")
    signatures = request.headers.get("webhook-signature")
    if not webhook_id or not timestamp or not signatures:
        raise HTTPException(status_code=401, detail="Missing signature headers")

    try:
        age = abs(time.time() - int(timestamp))
        key = base64.b64decode(secret.removeprefix("whsec_"))
    except (ValueError, binascii.Error):
        raise HTTPException(status_code=401, detail="Invalid signature")
    if age > SIGNATURE_TOLERANCE_SECONDS:
        raise HTTPException(status_code=401, detail="Stale webhook timestamp")

    body = await request.body()
    signed = f"{webhook_id}.{timestamp}.".encode() + body
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest())
    for candidate in signatures.split():
        _, _, value = candidate.partition(",")
        if hmac.compare_digest(expected, value.encode()):
            return body
    raise HTTPException(status_code=401, detail="Invalid signature")


@router.post("/replicate")
async def replicate_webhook(request: Request, session: Session = Depends(get_session)):
    """
    Handle webhook callbacks from Replicate.
    """
    body = await verify_replicate_signature(request)
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid payload")
    
    # Replicate payload structure:
    # { "id": "...", "status": "succeeded", "output": ..., "error": ..., "logs": ... }
    
    prediction_id = payload.get("id")
    status = payload.get("status")
    
    if not prediction_id:
        return {"ok": False, "error": "Missing prediction_id"}

    # Find the job
    job = session.exec(select(AsyncJob).where(AsyncJob.prediction_id == prediction_id)).first()
    
    if not job:
        print(f"Received webhook for unknown prediction: {prediction_id}")
        # Return 200 to acknowledge receipt even if we don't know the job, 
        # to prevent Replicate from retrying indefinitely.
        return {"ok": True} 
        
    print(f"Updating job {job.id} (prediction {prediction_id}) -> {status}")

    # Update job fields
    job.status = status
    
    if status == "succeeded":
        # Output can be any structure, save as JSON string
        job.output_payload = json.dumps(payload.get("output"))
    
    if status == "failed":
         job.error_message = payload.get("error")
         
    job.updated_at = int(time.time() * 1000)
    
    session.add(job)
    session.commit()
    
    return {"ok": True}
