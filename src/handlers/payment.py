# from aiogram import Router, F
# from aiogram.types import Message, LabeledPrice
# from src.config.settings import settings

# router = Router()

# @router.message(F.text == "/premium")
# async def premium_offer(message: Message):
#     if not await is_premium_group(message.chat.id):
#         prices = [LabeledPrice(label="Premium Subscription", amount=500)]
        
#         await message.bot.send_invoice(
#             chat_id=message.from_user.id,
#             title="Group Premium",
#             description=f"Premium features for {message.chat.title}",
#             provider_token=settings.TELEGRAM_PAYMENTS_TOKEN,
#             currency="USD",
#             prices=prices,
#             payload=json.dumps({"group_id": message.chat.id}),
#             need_name=True,
#             need_email=True
#         )

# @router.message(F.content_type == "successful_payment")
# async def payment_success(message: Message):
#     payload = json.loads(message.successful_payment.invoice_payload)
#     await activate_premium(payload["group_id"])
#     await message.answer("? Premium activated!")