# src/services/payments.py
import stripe
from src.config.settings import settings

# Initialize Stripe only if API key is provided
if hasattr(settings, 'STRIPE_SECRET_KEY') and settings.STRIPE_SECRET_KEY:
    stripe.api_key = settings.STRIPE_SECRET_KEY

def verify_stripe_webhook(charge_id: str) -> bool:
    """Prevent payment spoofing"""
    # Check if Stripe is configured
    if not hasattr(settings, 'STRIPE_SECRET_KEY') or not settings.STRIPE_SECRET_KEY:
        return True  # Dev mode fallback when payments are disabled
        
    try:
        charge = stripe.Charge.retrieve(charge_id)
        return charge.amount == 500 and charge.currency == "usd"
    except stripe.error.StripeError:
        return False

async def activate_premium(group_id: int, months: int, db_session):
    # This would update the group's premium status in the DB
    # For now we'll just print it
    print(f"Activating premium for group {group_id} for {months} months")
    # In real implementation:
    # group = await get_group_config(db_session, group_id)
    # group.is_premium = True
    # group.premium_expiry = ...
    # await db_session.commit()