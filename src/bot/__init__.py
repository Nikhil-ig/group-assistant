# src/bot/__init__.py (new file)
import logging
import sys
from rich.logging import RichHandler
from rich.traceback import install

# Install rich traceback handler
install(show_locals=True)

# Configure logging with rich
logging.basicConfig(
    level="INFO",
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(
        rich_tracebacks=True,
        tracebacks_show_locals=True,
        markup=True,
        show_time=True,
        show_level=True,
        show_path=True
    )]
)
logger = logging.getLogger("guardian_bot")

# Global error handler
def global_exception_handler(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    
    logger.critical(
        "[bold red]Uncaught exception:[/]", 
        exc_info=(exc_type, exc_value, exc_traceback),
        extra={"markup": True}
    )

sys.excepthook = global_exception_handler