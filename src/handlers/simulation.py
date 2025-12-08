# import json
# from aiogram import Router, F
# from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
# from aiogram.filters import Command, CommandObject

# from src.services.simulation import SimulationEngine
# from src.services.moderation import ModerationEngine

# router = Router()

# # @router.message(Command("simulate"))
# # async def cmd_simulate(msg: Message, command: CommandObject):
# #     # In a real app, check if user is admin
    
# #     args = command.args.split() if command.args else []
# #     if len(args) < 2:
# #         await msg.reply("Usage: /simulate <rule> <params>\nExample: /simulate anti_spam 5 10")
# #         return
    
# #     rule_type = args[0]
# #     params = args[1:]
    
# #     try:
# #         # Create a fresh session for the simulation
# #         session = AsyncSessionLocal()
# #         mod_engine = ModerationEngine()
# #         sim_engine = SimulationEngine(mod_engine, session)
        
# #         report = await sim_engine.run(msg.chat.id, rule_type, params)
# #         await session.close()
        
# #         # Generate human-readable report
# #         text = f"? *Simulation Results* for `{rule_type}`:\n\n"
# #         text += f"• Analyzed {report.total_messages} messages\n"
# #         text += f"• Would affect {len(report.affected_users)} users\n"
# #         text += f"• Risk Level: {report.risk_level}\n\n"
        
# #         if report.actions:
# #             text += "? *Top affected users*:\n"
# #             sorted_users = sorted(report.affected_users.items(), key=lambda x: x[1], reverse=True)[:3]
# #             for user_id, count in sorted_users:
# #                 # In real app, resolve user_id to name
# #                 text += f"- User {user_id}: {count} actions\n"
        
# #         # Actionable buttons
# #         keyboard = InlineKeyboardMarkup(inline_keyboard=[
# #             [InlineKeyboardButton(text="? Apply Rule", callback_data=f"apply_sim:{rule_type}:{json.dumps(params)}")],
# #             [InlineKeyboardButton(text="? Cancel", callback_data="cancel_sim")]
# #         ])
        
# #         await msg.reply(text, reply_markup=keyboard, parse_mode="Markdown")
# #     except Exception as e:
# #         await msg.reply(f"? Simulation failed: {str(e)}")

# @router.message(Command("simulate"))
# async def cmd_simulate(msg: Message, command: CommandObject):
#     args = command.args.split() if command.args else []
#     if len(args) < 2:
#         await msg.reply("Usage: /simulate &lt;rule&gt; &lt;params&gt;\nExample: /simulate anti_spam 5 10", parse_mode="HTML")
#         return
    
#     rule_type = args[0]
#     params = args[1:]

#     try:
#         mod_engine = ModerationEngine()
#         sim_engine = SimulationEngine(mod_engine)

#         report = await sim_engine.run(msg.chat.id, rule_type, params)

#         text = (
#             f"**Simulation Results** for `{rule_type}`:\n\n"
#             f"‚Ä¢ Analyzed {report.total_messages} messages\n"
#             f"‚Ä¢ Would affect {len(report.affected_users)} users\n"
#             f"‚Ä¢ Risk Level: {report.risk_level}\n\n"
#         )

#         if report.actions:
#             text += "### Top affected users:\n"
#             sorted_users = sorted(report.affected_users.items(), key=lambda x: x[1], reverse=True)[:3]
#             for user_id, count in sorted_users:
#                 text += f"- User {user_id}: {count} actions\n"

#         safe_params = "|".join(params)

#         keyboard = InlineKeyboardMarkup(inline_keyboard=[
#             [InlineKeyboardButton(text="? Apply Rule",
#                                   callback_data=f"apply_sim:{rule_type}:{safe_params}")],
#             [InlineKeyboardButton(text="? Cancel", callback_data="cancel_sim")]
#         ])

#         await msg.reply(text, reply_markup=keyboard, parse_mode="Markdown")

#     except Exception as e:
#         await msg.reply(f"?? Simulation failed: {str(e)}")
