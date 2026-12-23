import unittest

from modules.editor_tools import sanitize_weather_entry


class WeatherLayerSanitizationTests(unittest.TestCase):
    def test_visibility_and_zero_parallax_are_preserved(self) -> None:
        result = sanitize_weather_entry(
            {
                "WEATHER_ID": 1,
                "LAYERS": [
                    {
                        "TYPE": "color",
                        "COLOR": "#112233",
                        "VISIBLE": False,
                        "PARALLAX_X": 0,
                        "PARALLAX_Y": 0,
                    },
                    {"TYPE": "color", "COLOR": "#445566"},
                ],
            }
        )

        self.assertIsNotNone(result)
        layers = result["LAYERS"]
        self.assertFalse(layers[0]["VISIBLE"])
        self.assertEqual((layers[0]["PARALLAX_X"], layers[0]["PARALLAX_Y"]), (0, 0))
        self.assertTrue(layers[1]["VISIBLE"])
        self.assertEqual((layers[1]["PARALLAX_X"], layers[1]["PARALLAX_Y"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
