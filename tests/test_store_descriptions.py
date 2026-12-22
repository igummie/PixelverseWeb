import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class StoreDescriptionTests(unittest.TestCase):
    def test_descriptions_are_persisted_for_items_and_bundles(self) -> None:
        block_id = next(iter(app.BLOCKS_BY_ID))
        payload = app.SaveStoreBody(
            items=[
                app.StoreItemBody(
                    itemType="block",
                    itemId=block_id,
                    name="Featured block",
                    description="A single item description.",
                    price=5,
                ),
                app.StoreBundleBody(
                    kind="bundle",
                    bundleId="description-test",
                    name="Featured bundle",
                    description="A multi-item description.",
                    price=10,
                    items=[{"itemType": "block", "itemId": block_id, "count": 2}],
                ),
            ]
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            store_path = Path(temp_dir) / "store.json"
            with (
                patch.object(app, "STORE_PATH", store_path),
                patch.object(app, "BLOCKS_BY_ID", {block_id: {"NAME": "Test block"}}),
                patch.object(app, "load_seeds_payload", return_value={"seeds": []}),
            ):
                result = app.save_store_catalog(payload)

            self.assertEqual(
                [item["description"] for item in result["items"]],
                ["A single item description.", "A multi-item description."],
            )
            persisted = json.loads(store_path.read_text(encoding="utf-8"))
            self.assertEqual(
                [item["description"] for item in persisted["items"]],
                ["A single item description.", "A multi-item description."],
            )

    def test_store_description_length_is_limited(self) -> None:
        with self.assertRaises(ValueError):
            app.StoreItemBody(
                itemType="block",
                itemId=1,
                description="x" * 501,
                price=0,
            )


if __name__ == "__main__":
    unittest.main()
