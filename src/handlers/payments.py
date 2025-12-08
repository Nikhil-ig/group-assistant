# src/handlers/payments.py
import json
from aiogram import Router, F
from aiogram.types import Message, LabeledPrice, ContentType
from aiogram.filters import Command

from src.config.settings import settings
from src.services.payments import verify_stripe_webhook, activate_premium
from src.services.database import AsyncSessionLocal

router = Router()

PREMIUM_PRICE = LabeledPrice(label="Premium Subscription", amount=500)  # $5.00

@router.message(Command("premium"))
async def premium_offer(msg: Message):
    # Check if payments are enabled
    if not settings.ENABLE_PAYMENT_PROCESSING:
        await msg.reply("💎 Premium features are not available at the moment.")
        return
    
    # Check if already premium (mock check)
    # if await db.is_premium(msg.chat.id):
    #     await msg.reply("? You already have premium features!")
    #     return
    
    # Send invoice
    await msg.bot.send_invoice(
        chat_id=msg.chat.id,
        title="Group Premium",
        description=f"Premium features for {msg.chat.title}",
        provider_token="", # settings.TELEGRAM_PAYMENTS_TOKEN,
        currency="USD",
        prices=[PREMIUM_PRICE],
        start_parameter=f"premium_{msg.chat.id}",
        payload=json.dumps({"group_id": msg.chat.id, "type": "premium_subscription"}),
        need_name=True,
        need_email=True
    )

@router.message(F.content_type == ContentType.SUCCESSFUL_PAYMENT)
async def payment_success(msg: Message):
    # Only process if payments are enabled
    if not settings.ENABLE_PAYMENT_PROCESSING:
        return
        
    payload = json.loads(msg.successful_payment.invoice_payload)
    group_id = payload["group_id"]
    
    # Verify payment authenticity
    if not verify_stripe_webhook(msg.successful_payment.provider_payment_charge_id):
        print("Fake payment attempt")
        return
    
    # Activate premium
    session = AsyncSessionLocal()
    await activate_premium(group_id, 1, session)
    await session.close()
    
    # Notify group
    await msg.answer(
        "✅ <b>Premium activated!</b> New features:\n"
        "• Advanced AI moderation\n"
        "• Custom media welcome messages\n"
        "• Priority support\n"
        "Use /settings to configure",
        parse_mode="HTML"
    )