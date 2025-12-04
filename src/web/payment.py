from fastapi import APIRouter, Request, Header, HTTPException
import stripe
from src.config.settings import settings
from src.services.premium import activate_premium

router = APIRouter()
stripe.api_key = settings.STRIPE_SECRET_KEY

@router.post("/webhook/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(None)
):
    payload = await request.body()
    
    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature, settings.STRIPE_WEBHOOK_SECRET
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid signature")
    
    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        group_id = session["client_reference_id"]
        await activate_premium(group_id)
    
    return {"status": "success"}