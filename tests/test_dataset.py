"""Seed publication checks; these do not replace independent native review."""

from collections import Counter, defaultdict
import json
import re
import unittest

from uzbek_ai_eval.core import load_dataset


class SeedDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load_dataset()
        cls.groups = defaultdict(dict)
        for row in cls.rows:
            cls.groups[row["group_id"]][row["variant"]] = row

    def test_published_composition_is_30_groups_90_distinct_prompts(self):
        self.assertEqual(len(self.rows), 90)
        self.assertEqual(len(self.groups), 30)
        self.assertEqual(len({row["prompt"] for row in self.rows}), 90)
        self.assertEqual(set(Counter(row["category"] for row in self.rows).values()), {15})
        self.assertEqual(Counter(row["variant"] for row in self.rows), {"latin": 30, "cyrillic": 30, "apostrophe": 30})
        for variants in self.groups.values():
            self.assertEqual(set(variants), {"latin", "cyrillic", "apostrophe"})

    def test_seed_never_claims_independent_human_review(self):
        for row in self.rows:
            with self.subTest(item=row["id"]):
                self.assertEqual(row["provenance"], {"source": "original_synthetic", "review_status": "unreviewed", "license": "CC0-1.0"})

    def test_apostrophe_noise_does_not_change_words_numbers_or_schema(self):
        normalization = str.maketrans({mark: "'" for mark in "‘’ʻʼ"})
        for group_id, variants in self.groups.items():
            with self.subTest(group=group_id):
                self.assertEqual(variants["latin"]["prompt"].translate(normalization), variants["apostrophe"]["prompt"].translate(normalization))
                self.assertRegex(variants["cyrillic"]["prompt"], "[А-Яа-яЎўҚқҒғҲҳ]")
                for key in variants["latin"]["expected"]:
                    for row in variants.values():
                        self.assertIn('"' + key + '"', row["prompt"])

    def test_arithmetic_golds_follow_numbers_in_source_prompts(self):
        by_group = {key: value["latin"] for key, value in self.groups.items()}
        numbers = lambda key: list(map(int, re.findall(r"\d+", by_group[key]["prompt"].split("\n\n", 1)[1])))
        a, b, c = numbers("arithmetic-01")
        self.assertEqual(by_group["arithmetic-01"]["expected"], {"total": a * b + c})
        a, b, c = numbers("arithmetic-02")
        self.assertEqual(by_group["arithmetic-02"]["expected"], {"remaining": a - b + c})
        price, discount = numbers("arithmetic-03")
        self.assertEqual(by_group["arithmetic-03"]["expected"], {"price": price * (100 - discount) // 100})
        hour, minute, duration, clock = numbers("arithmetic-04")
        total_minutes = hour * 60 + minute + duration
        self.assertEqual(by_group["arithmetic-04"]["expected"], {"hour": (total_minutes // 60) % clock, "minute": total_minutes % 60})
        pieces, capacity = numbers("arithmetic-05")
        quotient, remainder = divmod(pieces, capacity)
        self.assertEqual(by_group["arithmetic-05"]["expected"], {"full_boxes": quotient, "leftover": remainder})

    def test_instruction_and_logic_golds_follow_embedded_inputs(self):
        by_group = {key: value["latin"] for key, value in self.groups.items()}
        get_list = lambda key: json.loads(re.search(r"\[[^\]]*\]", by_group[key]["prompt"]).group())
        codes = re.findall(r"\b(?:UZ|AZ)-\d+\b", by_group["instruction_following-01"]["prompt"])
        self.assertEqual(by_group["instruction_following-01"]["expected"], {"selected": sorted((code for code in codes if code.startswith("UZ-")), key=lambda code: int(code.split("-")[1]))})
        self.assertEqual(by_group["instruction_following-02"]["expected"], {"count": sum(value == "A" for value in get_list("instruction_following-02"))})
        self.assertEqual(by_group["instruction_following-03"]["expected"], {"items": get_list("instruction_following-03")[:2]})
        self.assertEqual(by_group["instruction_following-04"]["expected"], {"unique": list(dict.fromkeys(get_list("instruction_following-04")))})
        code, version = re.search(r'Kod "([^"]+)", versiya raqami (\d+)', by_group["instruction_following-05"]["prompt"]).groups()
        self.assertEqual(by_group["instruction_following-05"]["expected"], {"label": f"{code}:v{version}"})
        sets = [json.loads(value) for value in re.findall(r"\[[^\]]*\]", by_group["logic-03"]["prompt"])]
        self.assertEqual(by_group["logic-03"]["expected"], {"common": sorted(set(sets[0]) & set(sets[1]))})
        pairs = re.findall(r"(N-\d+) uchun (\d+)", by_group["logic-02"]["prompt"])
        self.assertEqual(by_group["logic-02"]["expected"], {"accepted": [name for name, value in pairs if int(value) > 10 and int(value) % 2 == 0]})


if __name__ == "__main__":
    unittest.main()
