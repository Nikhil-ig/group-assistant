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

async def activate_premium(group_id: int, months: int):
    """Update group's premium status in MongoDB."""
    from src.services.database import update_group_config, get_group_config
    from src.models.group import GroupConfig
    
    try:
        # Get current config
        config = await get_group_config(group_id)
        if not config:
            config_data = GroupConfig(group_id=group_id)
        else:
            config_data = GroupConfig(**config)
        
        # Mark as premium
        config_data.is_premium = True
        config_data.premium_months = months
        
        # Save to DB
        await update_group_config(group_id, config_data)
        print(f"✓ Premium activated for group {group_id} for {months} months")
    except Exception as e:
        print(f"✗ Error activating premium: {e}")