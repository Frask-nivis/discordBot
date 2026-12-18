import unittest

from cogs.boop import Boop
from cogs.glanze import Glanze
from cogs.groq_chat import GroqChat
from cogs.link_converter import LinkConverter
from cogs.pat import Pat
from cogs.ping import Ping
from cogs.random_person import RandomPerson


COMMANDS = (
    (Ping, "ping"),
    (RandomPerson, "choose-random-person"),
    (GroqChat, "ferra"),
    (LinkConverter, "convert"),
    (Pat, "pat"),
    (Boop, "boop"),
    (Glanze, "glanze"),
)


class AppCommandContextTests(unittest.TestCase):
    def test_every_slash_command_allows_dms_and_user_installs(self) -> None:
        for cog, command_name in COMMANDS:
            with self.subTest(command=command_name):
                command = next(
                    command
                    for command in cog.__cog_app_commands__
                    if command.name == command_name
                )

                self.assertTrue(command.allowed_contexts.guild)
                self.assertTrue(command.allowed_contexts.dm_channel)
                self.assertTrue(command.allowed_contexts.private_channel)
                self.assertTrue(command.allowed_installs.guild)
                self.assertTrue(command.allowed_installs.user)


if __name__ == "__main__":
    unittest.main()
