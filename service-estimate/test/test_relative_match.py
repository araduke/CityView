import unittest
from unittest.mock import patch

import numpy as np

from app import app
from relative_match import match_relative


class RelativeMatchTest(unittest.TestCase):
    def test_recovers_integer_translation_from_inexact_hint(self):
        rng = np.random.default_rng(42)
        scene = rng.integers(0, 256, (256, 384, 3), dtype=np.uint8)
        reference = scene[0:192, 0:256]
        target = scene[24:216, 72:328]

        match = match_relative(reference, target, 65, 20, 32, 32)

        self.assertIsNotNone(match)
        self.assertEqual((match['x'], match['y']), (72, 24))

    def test_rejects_flat_or_repeating_content(self):
        flat = np.full((128, 128, 3), 127, dtype=np.uint8)
        self.assertIsNone(match_relative(flat, flat, 0, 0, 32, 32))
        rng = np.random.default_rng(9)
        block = rng.integers(0, 256, (16, 16, 3), dtype=np.uint8)
        repeated = np.tile(block, (8, 8, 1))
        self.assertIsNone(match_relative(repeated, repeated, 0, 0, 32, 32))

    def test_rejects_unrelated_or_out_of_range_matches(self):
        rng = np.random.default_rng(12)
        reference = rng.integers(0, 256, (192, 192, 3), dtype=np.uint8)
        unrelated = rng.integers(0, 256, (192, 192, 3), dtype=np.uint8)
        self.assertIsNone(match_relative(reference, unrelated, 0, 0, 32, 32))
        target = np.roll(reference, 20, axis=1)
        self.assertIsNone(match_relative(reference, target, 0, 0, 5, 5))

    def test_rejects_even_local_pixel_disagreement(self):
        rng = np.random.default_rng(42)
        reference = rng.integers(0, 256, (128, 128, 3), dtype=np.uint8)
        target = reference.copy()
        target[17, 18, 0] ^= 255
        self.assertIsNone(match_relative(reference, target, 0, 0, 10, 10))

    def test_api_exposes_no_match_without_falling_back_to_hint(self):
        image = np.zeros((128, 128, 3), dtype=np.uint8)
        with patch('app.fetch_image', return_value=image):
            response = app.test_client().post('/match', json={
                'reference_path': '/ref.png',
                'target_path': '/target.png',
                'hint_x': 0,
                'hint_y': 0,
                'max_shift_x': 20,
                'max_shift_y': 20,
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {'match': None})


if __name__ == '__main__':
    unittest.main()
