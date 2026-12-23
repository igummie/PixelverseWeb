import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

import app


class StoreLootBundleTests(unittest.TestCase):
    def test_loot_bundle_defaults_to_equal_weights_when_saved(self) -> None:
        block_ids = list(app.BLOCKS_BY_ID)[:2]
        self.assertEqual(len(block_ids), 2)
        payload = app.SaveStoreBody(
            items=[
                app.StoreBundleBody(
                    kind="bundle",
                    bundleId="equal-odds",
                    name="Equal odds",
                    price=25,
                    selectionCount=1,
                    items=[
                        app.StoreBundleContentBody(
                            itemType="block",
                            itemId=block_id,
                            count=2,
                        )
                        for block_id in block_ids
                    ],
                )
            ]
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            store_path = Path(temp_dir) / "store.json"
            with (
                patch.object(app, "STORE_PATH", store_path),
                patch.object(
                    app,
                    "BLOCKS_BY_ID",
                    {block_id: {"NAME": f"Block {block_id}"} for block_id in block_ids},
                ),
                patch.object(app, "load_seeds_payload", return_value={"seeds": []}),
            ):
                result = app.save_store_catalog(payload)

            bundle = result["items"][0]
            self.assertEqual(bundle["selectionCount"], 1)
            self.assertEqual([content["chanceWeight"] for content in bundle["items"]], [1, 1])
            persisted = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted["items"], result["items"])

    def test_loot_bundle_requires_enough_positive_weight_options(self) -> None:
        block_ids = list(app.BLOCKS_BY_ID)[:2]
        payload = app.SaveStoreBody(
            items=[
                app.StoreBundleBody(
                    kind="bundle",
                    bundleId="not-enough-options",
                    name="Not enough options",
                    price=25,
                    selectionCount=2,
                    items=[
                        app.StoreBundleContentBody(
                            itemType="block",
                            itemId=block_ids[0],
                            count=1,
                            chanceWeight=1,
                        ),
                        app.StoreBundleContentBody(
                            itemType="block",
                            itemId=block_ids[1],
                            count=1,
                            chanceWeight=0,
                        ),
                    ],
                )
            ]
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(app, "STORE_PATH", Path(temp_dir) / "store.json"),
                patch.object(app, "BLOCKS_BY_ID", {block_id: {} for block_id in block_ids}),
                patch.object(app, "load_seeds_payload", return_value={"seeds": []}),
            ):
                with self.assertRaises(HTTPException) as error:
                    app.save_store_catalog(payload)

        self.assertEqual(error.exception.status_code, 400)

    def test_weighted_selection_returns_distinct_item_types_with_configured_counts(self) -> None:
        entry = {
            "selectionCount": 2,
            "items": [
                {"itemType": "block", "itemId": 10, "count": 2, "chanceWeight": 1},
                {"itemType": "seed", "itemId": 20, "count": 5, "chanceWeight": 3},
                {"itemType": "block", "itemId": 30, "count": 7, "chanceWeight": 0},
            ],
        }

        with patch.object(app.secrets, "randbelow", side_effect=[3, 0]) as randbelow:
            selected = app.select_store_bundle_contents(entry)

        self.assertEqual([(item["itemType"], item["itemId"], item["count"]) for item in selected], [
            ("seed", 20, 5),
            ("block", 10, 2),
        ])
        self.assertEqual([call.args for call in randbelow.call_args_list], [(4,), (1,)])


if __name__ == "__main__":
    unittest.main()
