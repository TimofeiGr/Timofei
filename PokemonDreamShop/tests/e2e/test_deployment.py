"""Read-only infrastructure acceptance check for the deployed staging release."""

import json
import os
import unittest
from urllib.request import urlopen


@unittest.skipUnless(os.environ.get("SHOP_CI_RELEASE"), "release check runs in the pipeline")
class DeploymentTests(unittest.TestCase):
    def test_staging_health_identifies_release_and_service(self):
        with urlopen(os.environ["E2E_BASE_URL"] + "/healthz", timeout=5) as response:
            info = json.load(response)
        self.assertEqual(info["release"], os.environ["SHOP_CI_RELEASE"])
        self.assertEqual(info["environment"], "e2e")
        self.assertEqual(info.get("service"), "PokemonDreamShop")
