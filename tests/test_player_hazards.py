import math
import unittest

from modules.player_hazards import (
    apply_player_hazard_damage,
    find_player_hazard_contact,
    initialize_player_health,
    regenerate_player_health,
    should_trigger_player_bounce,
)


class PlayerHazardTests(unittest.TestCase):
    def create_world(self, block_id: int, block_type: str, x: int = 1, y: int = 2) -> dict:
        width = 4
        height = 4
        foreground = [0] * (width * height)
        foreground[y * width + x] = block_id
        return {
            "width": width,
            "height": height,
            "foreground": foreground,
            "background": [0] * (width * height),
        }

    def test_bounce_only_triggers_from_above_and_uses_configured_strength(self) -> None:
        world = self.create_world(12, "BOUNCE")
        blocks = {12: {"BLOCK_TYPE": "BOUNCE", "BOUNCE_STRENGTH": 1}}

        landing = find_player_hazard_contact(world, blocks, 1, 0.98, 1, 1.08)
        standing = find_player_hazard_contact(world, blocks, 1, 1.08, 1, 1.08)
        side = find_player_hazard_contact(world, blocks, 0.2, 2, 0.28, 2)

        self.assertIsNotNone(landing)
        self.assertIsNotNone(standing)
        self.assertEqual(landing.velocity_x, 0)
        self.assertAlmostEqual(landing.velocity_y, -math.sqrt(56))
        self.assertAlmostEqual(standing.velocity_y, -math.sqrt(56))
        self.assertIsNone(side)

    def test_death_block_triggers_while_player_is_standing_on_it(self) -> None:
        world = self.create_world(11, "DEATH")
        blocks = {11: {"BLOCK_TYPE": "DEATH"}}

        contact = find_player_hazard_contact(world, blocks, 1, 1.08, 1, 1.08)

        self.assertIsNotNone(contact)
        self.assertEqual(contact.damage, 100)

    def test_noclip_ignores_bounce_damage_and_death_blocks(self) -> None:
        for block_id, block_type in (
            (11, "DEATH"),
            (12, "BOUNCE"),
            (13, "BOUNCE_ROUND"),
            (14, "HURT"),
            (15, "BURN"),
        ):
            with self.subTest(block_type=block_type):
                world = self.create_world(block_id, block_type)
                blocks = {
                    block_id: {
                        "BLOCK_TYPE": block_type,
                        "DAMAGE": 40,
                        "BOUNCE_STRENGTH": 3,
                    }
                }

                contact = find_player_hazard_contact(
                    world,
                    blocks,
                    1,
                    1.08,
                    1,
                    1.08,
                    noclip_enabled=True,
                )

                self.assertIsNone(contact)

    def test_round_bounce_pushes_away_from_a_side_impact(self) -> None:
        world = self.create_world(13, "BOUNCE_ROUND")
        blocks = {13: {"BLOCK_TYPE": "BOUNCE_ROUND", "BOUNCE_STRENGTH": 3}}

        contact = find_player_hazard_contact(world, blocks, 0.2, 2, 0.28, 2)

        self.assertIsNotNone(contact)
        self.assertLess(contact.velocity_x, 0)
        self.assertAlmostEqual(
            (contact.velocity_x**2 + contact.velocity_y**2) ** 0.5,
            math.sqrt(168),
        )

    def test_round_bounce_triggers_while_stationary_on_top(self) -> None:
        world = self.create_world(13, "BOUNCE_ROUND")
        blocks = {13: {"BLOCK_TYPE": "BOUNCE_ROUND", "BOUNCE_STRENGTH": 3}}

        contact = find_player_hazard_contact(world, blocks, 1.2, 1.08, 1.2, 1.08)

        self.assertIsNotNone(contact)
        self.assertGreater(contact.velocity_x, 0)
        self.assertLess(contact.velocity_y, 0)

    def test_hurt_block_can_damage_and_bounce_in_the_same_contact(self) -> None:
        world = self.create_world(14, "HURT")
        blocks = {
            14: {
                "BLOCK_TYPE": "HURT",
                "DAMAGE": 40,
                "BOUNCE_STRENGTH": 1,
            }
        }

        contact = find_player_hazard_contact(world, blocks, 1, 0.98, 1, 1.08)

        self.assertIsNotNone(contact)
        self.assertEqual(contact.damage, 40)
        self.assertLess(contact.velocity_y, 0)
        self.assertAlmostEqual(
            (contact.velocity_x**2 + contact.velocity_y**2) ** 0.5,
            math.sqrt(56),
        )

    def test_hurt_block_triggers_when_hit_from_underneath(self) -> None:
        world = self.create_world(14, "HURT")
        blocks = {
            14: {
                "BLOCK_TYPE": "HURT",
                "DAMAGE": 40,
                "BOUNCE_STRENGTH": 1,
            }
        }

        contact = find_player_hazard_contact(world, blocks, 1, 3.1, 1, 2.8)

        self.assertIsNotNone(contact)
        self.assertEqual(contact.damage, 40)
        self.assertGreater(contact.velocity_y, 0)

    def test_hurt_block_triggers_when_player_is_just_below_its_bottom_edge(self) -> None:
        world = self.create_world(71, "HURT")
        blocks = {71: {"BLOCK_TYPE": "HURT", "DAMAGE": 40}}

        contact = find_player_hazard_contact(world, blocks, 1, 3.01, 1, 3.01)

        self.assertIsNotNone(contact)
        self.assertEqual(contact.damage, 40)
        self.assertIsNone(find_player_hazard_contact(world, blocks, 1, 3.06, 1, 3.06))

    def test_hurt_bounce_matches_round_bounce_from_stationary_contacts(self) -> None:
        round_world = self.create_world(13, "BOUNCE_ROUND")
        hurt_world = self.create_world(14, "HURT")
        round_blocks = {13: {"BLOCK_TYPE": "BOUNCE_ROUND", "BOUNCE_STRENGTH": 3}}
        hurt_blocks = {
            14: {
                "BLOCK_TYPE": "HURT",
                "DAMAGE": 10,
                "BOUNCE_STRENGTH": 3,
            }
        }

        for x, y, expected_x_sign in ((1.2, 1.08, 1), (0.28, 2.2, -1)):
            with self.subTest(x=x, y=y):
                round_contact = find_player_hazard_contact(
                    round_world, round_blocks, x, y, x, y
                )
                hurt_contact = find_player_hazard_contact(
                    hurt_world, hurt_blocks, x, y, x, y
                )

                self.assertIsNotNone(round_contact)
                self.assertIsNotNone(hurt_contact)
                self.assertAlmostEqual(hurt_contact.velocity_x, round_contact.velocity_x)
                self.assertAlmostEqual(hurt_contact.velocity_y, round_contact.velocity_y)
                self.assertEqual(hurt_contact.damage, 10)
                if expected_x_sign > 0:
                    self.assertGreater(hurt_contact.velocity_x, 0)
                else:
                    self.assertLess(hurt_contact.velocity_x, 0)

    def test_hazard_contact_uses_the_block_sound_choice(self) -> None:
        cases = (
            ("HURT", "HURT_SOUND_TYPE", "magic"),
            ("DEATH", "DEATH_SOUND_TYPE", "explosion"),
            ("BOUNCE", "BOUNCE_SOUND_TYPE", "spring"),
            ("BOUNCE_ROUND", "BOUNCE_SOUND_TYPE", "spring"),
        )
        for block_type, sound_field, sound_type in cases:
            with self.subTest(block_type=block_type):
                world = self.create_world(16, block_type)
                block = {"BLOCK_TYPE": block_type, sound_field: sound_type}
                if block_type == "HURT":
                    block["DAMAGE"] = 10
                if block_type in {"BOUNCE", "BOUNCE_ROUND"}:
                    block["BOUNCE_STRENGTH"] = 1

                contact = find_player_hazard_contact(
                    world, {16: block}, 1, 1.08, 1, 1.08
                )

                self.assertIsNotNone(contact)
                self.assertEqual(contact.sound_type, sound_type)

    def test_legacy_burn_blocks_remain_damaging(self) -> None:
        world = self.create_world(15, "BURN")
        blocks = {15: {"BLOCK_TYPE": "BURN", "BURN_DAMAGE": 25}}

        contact = find_player_hazard_contact(world, blocks, 1, 0.98, 1, 1.08)

        self.assertIsNotNone(contact)
        self.assertEqual(contact.damage, 25)
        self.assertEqual(contact.velocity_y, 0)

    def test_health_damage_cooldown_and_delayed_regeneration(self) -> None:
        player = {}
        initialize_player_health(player, 0)
        self.assertTrue(apply_player_hazard_damage(player, 20, 1))
        self.assertEqual(player["health"], 80)
        self.assertFalse(apply_player_hazard_damage(player, 20, 1.19))
        self.assertTrue(apply_player_hazard_damage(player, 20, 1.2))
        self.assertEqual(player["health"], 60)

        self.assertFalse(regenerate_player_health(player, 4.19))
        self.assertFalse(regenerate_player_health(player, 4.2))
        self.assertEqual(player["health"], 60)
        self.assertTrue(regenerate_player_health(player, 5.2))
        self.assertEqual(player["health"], 75)

    def test_bounce_trigger_retries_after_a_brief_contact_cooldown(self) -> None:
        player = {}
        initialize_player_health(player, 0)

        self.assertTrue(should_trigger_player_bounce(player, 1.0))
        self.assertFalse(should_trigger_player_bounce(player, 1.19))
        self.assertTrue(should_trigger_player_bounce(player, 1.21))


if __name__ == "__main__":
    unittest.main()
