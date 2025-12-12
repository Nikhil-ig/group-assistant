# # run.py (new main entry point)
# import asyncio
# import os
# import sys
# from src.bot import main as bot_main
# from src.web.api import main as api_main
# import uvicorn
# import logging

# logger = logging.getLogger("guardian_bot")

# def setup_environment():
#     """Setup environment variables and configuration"""
#     # Load environment variables from .env file
#     from dotenv import load_dotenv
#     load_dotenv()
    
#     # Set PYTHONPATH
#     project_root = os.path.dirname(os.path.abspath(__file__))
#     sys.path.insert(0, project_root)
    
#     # Configure logging
#     import src.bot
#     logger.info("[bold green]✅ Environment configured successfully[/]", extra={"markup": True})

# async def run_bot_and_api():
#     """Run bot and API server concurrently"""
#     try:
#         # Start bot in background task
#         bot_task = asyncio.create_task(bot_main.main())
        
#         # Start API server
#         config = uvicorn.Config(
#             "src.api.main:app",
#             host="0.0.0.0",
#             port=8001,
#             reload=settings.RELOAD,
#             workers=settings.WORKERS,
#             log_level="info"
#         )
#         server = uvicorn.Server(config)
        
#         # Run API server in separate thread
#         api_task = asyncio.to_thread(server.run)
        
#         logger.info("[bold green]🚀 Starting Guardian Bot and API Server[/]", extra={"markup": True})
        
#         # Wait for both to complete
#         await asyncio.gather(bot_task, api_task)
        
#     except KeyboardInterrupt:
#         logger.info("[bold yellow]🛑 Graceful shutdown initiated[/]", extra={"markup": True})
#     except Exception as e:
#         logger.critical(f"[bold red]🔥 Critical error[/]: {str(e)}", exc_info=True, extra={"markup": True})
#         sys.exit(1)
#     finally:
#         logger.info("[bold green]✅ Shutdown complete[/]", extra={"markup": True})

# if __name__ == "__main__":
#     setup_environment()
#     asyncio.run(run_bot_and_api())