import unittest
from aiogram.types import Message
from src.handlers.admin import save_admins
from unittest.mock import AsyncMock, MagicMock

class TestAdminHandlers(unittest.TestCase):

    def setUp(self):
        self.msg = MagicMock(spec=Message)
        self.msg.chat.id = 1003447608920
        self.msg.bot.get_chat = AsyncMock(return_value=self.msg)
        self.msg.bot.get_administrators = AsyncMock(return_value=[
            MagicMock(user=MagicMock(id=1, full_name="Admin One", username="admin1")),
            MagicMock(user=MagicMock(id=2, full_name="Admin Two", username="admin2")),
        ])

    def test_save_admins(self):
        # Call the function to test
        result = save_admins(self.msg)
        self.assertIsNone(result)  # Assuming the function returns None

if __name__ == "__main__":
    unittest.main()