import json
import unittest

from check_localization import compare


class JsonNumberTests(unittest.TestCase):
    def findings(self, source, target):
        findings = []
        compare(json.loads(source), json.loads(target), "", findings)
        return [item.code for item in findings]

    def test_number_notation_does_not_change_json_type(self):
        for source, target in [("1", "1.0"), ("1e0", "1")]:
            with self.subTest(source=source, target=target):
                self.assertEqual(self.findings(source, target), [])

    def test_numbers_remain_distinct_from_booleans_and_strings(self):
        for source, target in [("1", "true"), ("false", "0.0"), ('"1"', "1")]:
            with self.subTest(source=source, target=target):
                self.assertEqual(self.findings(source, target), ["type-changed"])
