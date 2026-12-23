import unittest

from modules.ws_player_actions import respawn_player_to_door


class RespawnPlayerTests(unittest.IsolatedAsyncioTestCase):
    async def test_manual_respawn_announces_death_before_teleport(self) -> None:
        player = {"x": 2.5, "y": 3.25}
        world = {"players": {"player-1": player}}
        messages = []

        async def broadcast(_world, payload):
            messages.append(payload)

        did_respawn = await respawn_player_to_door(
            world=world,
            player_id="player-1",
            get_spawn_from_door=lambda _world: (8.0, 9.0),
            broadcast_to_world=broadcast,
            announce_death=True,
        )

        self.assertTrue(did_respawn)
        self.assertEqual(
            messages,
            [
                {"type": "player_died", "id": "player-1", "x": 2.5, "y": 3.25},
                {"type": "player_moved", "id": "player-1", "x": 8.0, "y": 9.0, "teleport": True},
            ],
        )
        self.assertEqual((player["x"], player["y"]), (8.0, 9.0))
