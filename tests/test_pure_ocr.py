from __future__ import annotations

import inspect
import unittest

import api_app
from ocr_api import adapter, routes


class PureOcrTests(unittest.TestCase):
    def test_no_ppstructurev3_symbols_remain(self):
        source = "\n".join(
            inspect.getsource(module)
            for module in (adapter, routes)
        )
        self.assertNotIn("PPStructureV3", source)
        self.assertNotIn("PP-StructureV3", source)

    def test_health_route_still_exists(self):
        paths = set(api_app.app.openapi()["paths"])
        self.assertIn("/devocr/v1/health", paths)


if __name__ == "__main__":
    unittest.main()
