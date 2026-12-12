"""Safety and consistency checks for the official source allowlist."""

import unittest
from urllib.parse import urlparse

from source_registry import OFFICIAL_SOURCES


class OfficialSourceRegistryTests(unittest.TestCase):
    def test_source_ids_are_unique(self):
        ids = [source["id"] for source in OFFICIAL_SOURCES]
        self.assertEqual(len(ids), len(set(ids)))

    def test_each_source_has_https_base_and_discovery_urls(self):
        for source in OFFICIAL_SOURCES:
            with self.subTest(source=source["id"]):
                self.assertTrue(source["enabled"])
                self.assertGreater(source["checkIntervalMinutes"], 0)

                urls = [source["baseUrl"], *source["discoveryUrls"]]
                self.assertTrue(urls)

                for url in urls:
                    parsed = urlparse(url)
                    self.assertEqual(parsed.scheme, "https")
                    self.assertIsNotNone(parsed.hostname)
                    self.assertIn(parsed.hostname, source["allowedDomains"])

    def test_registry_has_expected_initial_official_sources(self):
        ids = {source["id"] for source in OFFICIAL_SOURCES}
        self.assertIn("teletalk_alljobs", ids)
        self.assertIn("bpsc_main", ids)


if __name__ == "__main__":
    unittest.main()
