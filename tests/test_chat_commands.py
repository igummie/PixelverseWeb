import unittest
from unittest.mock import patch

from modules import player_data
from modules.chat_commands import process_chat_command

with patch.object(player_data, "initialize_db"):
    import app as pixelverse_app


class ChatCommandPermissionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.player = {
            "id": "caller",
            "username": "Caller",
            "permission_level": "Player",
            "profile_key": "user:10",
            "x": 1.0,
            "y": 2.0,
        }
        self.world = {
            "name": "test",
            "width": 10,
            "height": 10,
            "foreground": [0] * 100,
            "players": {"caller": self.player},
            "world_lock": {
                "owner_key": "user:20",
                "admins": [],
                "public_access": False,
            },
        }

    def command(
        self,
        message: str,
        *,
        permission_level: str | None = None,
        world_access: bool = False,
    ) -> dict:
        return process_chat_command(
            raw_message=message,
            client_id="caller",
            client_username="Caller",
            world=self.world,
            permission_level=permission_level or self.player["permission_level"],
            world_access=world_access,
        )

    def test_help_shows_only_commands_available_by_rank_and_world_access(self) -> None:
        self.assertEqual(
            self.command("/?")["sender_message"],
            "Commands: /?, /news",
        )

        mod_help = self.command("/?", permission_level="Mod")["sender_message"]
        self.assertIn("/noclip", mod_help)
        self.assertIn("/fly", mod_help)
        self.assertIn("/event <id>", mod_help)
        self.assertNotIn("/update", mod_help)
        self.assertNotIn("/pull", mod_help)

        admin_help = self.command("/?", permission_level="Admin")["sender_message"]
        self.assertIn("/bypass", admin_help)
        self.assertIn("/update <countdown>", admin_help)
        self.assertNotIn("/door", admin_help)

        world_help = self.command("/?", world_access=True)["sender_message"]
        self.assertIn("/pull <user>", world_help)
        self.assertIn("/to <user>", world_help)
        self.assertIn("/door <x> <y>", world_help)
        self.assertNotIn("/noclip", world_help)

        owner_help = self.command("/?", permission_level="Owner")["sender_message"]
        self.assertIn("/pull <user>", owner_help)
        self.assertIn("/to <user>", owner_help)
        self.assertIn("/door <x> <y>", owner_help)

    def test_owner_can_use_world_commands_without_world_access(self) -> None:
        self.world["players"]["target"] = {
            "username": "Target",
            "x": 3.0,
            "y": 4.0,
        }

        self.assertEqual(
            self.command("/pull Target", permission_level="Owner")["teleports"][0]["id"],
            "target",
        )
        self.assertEqual(
            self.command("/to Target", permission_level="Owner")["teleports"][0]["id"],
            "caller",
        )
        self.assertEqual(
            self.command("/door 4 5", permission_level="Owner")["door_move"],
            {"x": 4, "y": 5},
        )

    def test_bypass_grants_temporary_world_admin_access_without_changing_lock(self) -> None:
        self.player["permission_level"] = "Admin"
        original_lock = dict(self.world["world_lock"])

        enabled = self.command("/bypass")
        self.assertTrue(self.player["world_bypass"])
        self.assertTrue(enabled["world_role_changed"])
        self.assertEqual(self.world["world_lock"], original_lock)
        self.assertEqual(pixelverse_app.get_world_role(self.world, self.player), "admin")
        self.assertTrue(pixelverse_app.can_edit_world(self.world, self.player))
        self.assertFalse(pixelverse_app.can_manage_world_lock(self.world, self.player))

        self.command("/bypass")
        self.assertFalse(self.player["world_bypass"])
        self.assertEqual(pixelverse_app.get_world_role(self.world, self.player), "server_admin")
        self.assertFalse(pixelverse_app.can_edit_world(self.world, self.player))
        self.assertEqual(self.world["world_lock"], original_lock)

    def test_bypass_is_admin_only(self) -> None:
        result = self.command("/bypass")
        self.assertIn("requires Admin permission", result["sender_message"])
        self.assertNotIn("world_bypass", self.player)

    def test_news_and_world_access_commands_use_the_requested_permissions(self) -> None:
        self.world["players"].clear()
        news = self.command("/news")
        self.assertTrue(news["show_news"])

        self.world["players"]["caller"] = self.player
        denied_door = self.command("/door 4 5")
        self.assertIn("access to this world", denied_door["sender_message"])
        denied_pull = self.command("/pull Target")
        self.assertIn("access to this world", denied_pull["sender_message"])

        self.world["players"]["target"] = {
            "username": "Target",
            "x": 3.0,
            "y": 4.0,
        }
        allowed_to = self.command("/to Target", world_access=True)
        self.assertEqual(allowed_to["teleports"][0]["id"], "caller")
        self.assertEqual((self.player["x"], self.player["y"]), (3.0, 4.0))
        allowed_pull = self.command("/pull Target", world_access=True)
        self.assertEqual(allowed_pull["teleports"][0]["id"], "target")
        allowed_door = self.command("/door 4 5", world_access=True)
        self.assertEqual(allowed_door["door_move"], {"x": 4, "y": 5})

    def test_mod_commands_and_admin_update_permission(self) -> None:
        self.player["permission_level"] = "Player"
        self.assertIn(
            "requires Mod permission",
            self.command("/noclip")["sender_message"],
        )

        self.player["permission_level"] = "Mod"
        self.assertTrue(self.command("/fly")["state_update"]["flyEnabled"])
        self.assertTrue(self.command("/noclip")["state_update"]["noclipEnabled"])
        with patch("modules.chat_commands.trigger_event", return_value={"id": 5}):
            self.assertEqual(self.command("/event 5")["event_trigger"], {"id": 5})

        self.assertIn(
            "requires Admin permission",
            self.command("/update 10")["sender_message"],
        )
        self.player["permission_level"] = "Admin"
        self.assertEqual(self.command("/update 10")["update_countdown"], 10)


if __name__ == "__main__":
    unittest.main()
