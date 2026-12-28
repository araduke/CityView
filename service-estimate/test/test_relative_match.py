import unittest
from unittest.mock import patch

import numpy as np

from app import app
from relative_match import match_relative_candidates, pixels_match


class RelativeMatchTest(unittest.TestCase):
    def test_only_isolated_interior_pixel_differences_are_tolerated(self):
        reference = np.zeros((2048, 2048, 3), dtype=np.uint8)
        target = reference.copy()
        target[100, 100] = 255
        target[200, 200] = 255
        self.assertTrue(pixels_match(reference, target, 0, 0))
        matches = match_relative_candidates(reference, target, 0, 0, 10, 10)
        self.assertAlmostEqual(matches[0]['agreement'], 1 - 2 / (2048 * 2048))

        target[100, 101] = 255
        self.assertFalse(pixels_match(reference, target, 0, 0))
        target[100, 101] = 0
        target[300, 300] = 255
        target[400, 400] = 255
        target[500, 500] = 255
        self.assertFalse(pixels_match(reference, target, 0, 0))

    def test_small_edge_artifacts_are_tolerated_but_bounded(self):
        reference = np.zeros((4096, 4096, 3), dtype=np.uint8)
        target = reference.copy()
        target[-1, :32] = 255
        self.assertTrue(pixels_match(reference, target, 0, 0))
        target[-1, 32:65] = 255
        self.assertFalse(pixels_match(reference, target, 0, 0))

    def test_edge_artifact_can_match_in_narrow_overlap(self):
        reference = np.zeros((128, 8448, 3), dtype=np.uint8)
        target = reference.copy()
        target[0:13, 5000:5004] = 255
        self.assertTrue(pixels_match(reference, target, 0, 96))
        target[0:13, 5000:5004] = 0
        target[50:63, 5000:5004] = 255
        self.assertFalse(pixels_match(reference, target, 0, 0))

    def test_verify_accepts_multiple_exact_offsets_and_checks_small_overlaps(self):
        reference = np.zeros((128, 128, 3), dtype=np.uint8)
        target = reference.copy()
        self.assertTrue(pixels_match(reference, target, 0, 0))
        self.assertTrue(pixels_match(reference, target, 127, 0))
        target[0, 0] = 255
        self.assertFalse(pixels_match(reference, target, 127, 0))
        self.assertIsNone(pixels_match(reference, target, 128, 0))

    def test_verify_api_checks_the_proposed_offset(self):
        reference = np.zeros((128, 128, 3), dtype=np.uint8)
        target = reference.copy()
        target[0, 0] = 255
        with patch('app.fetch_image', side_effect=[reference, target]):
            response = app.test_client().post('/verify', json={
                'reference_path': '/ref.png', 'target_path': '/target.png',
                'x': 127, 'y': 0,
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {'matches': False})

    def test_recovers_integer_translation_from_inexact_hint(self):
        rng = np.random.default_rng(42)
        scene = rng.integers(0, 256, (256, 384, 3), dtype=np.uint8)
        reference = scene[0:192, 0:256]
        target = scene[24:216, 72:328]

        matches = match_relative_candidates(reference, target, 65, 20, 32, 32)

        self.assertIn((72, 24), [(match['x'], match['y']) for match in matches])

    def test_accepts_verified_offsets_for_flat_or_repeating_content(self):
        flat = np.full((128, 128, 3), 127, dtype=np.uint8)
        matches = match_relative_candidates(flat, flat, 0, 0, 32, 32)
        self.assertIn((0, 0), [(match['x'], match['y']) for match in matches])
        rng = np.random.default_rng(9)
        block = rng.integers(0, 256, (16, 16, 3), dtype=np.uint8)
        repeated = np.tile(block, (8, 8, 1))
        matches = match_relative_candidates(repeated, repeated, 0, 0, 32, 32)
        self.assertTrue(all(pixels_match(repeated, repeated, m['x'], m['y']) for m in matches))
        self.assertTrue(pixels_match(repeated, repeated, 16, 0))

    def test_checks_later_correlation_peaks(self):
        rng = np.random.default_rng(42)
        scene = rng.integers(0, 256, (128, 138, 3), dtype=np.uint8)
        reference, target = scene[:, :128], scene[:, 10:]
        correlation = np.zeros((128, 128), dtype=np.float32)
        correlation[0, 0] = 1.0
        correlation[0, 10] = 0.8
        with patch('relative_match.cv2.idft', return_value=correlation):
            matches = match_relative_candidates(reference, target, 0, 0, 20, 20)
        self.assertIn((10, 0), [(match['x'], match['y']) for match in matches])

    def test_out_of_range_peaks_do_not_hide_valid_candidates(self):
        rng = np.random.default_rng(42)
        scene = rng.integers(0, 256, (128, 138, 3), dtype=np.uint8)
        correlation = np.zeros((128, 128), dtype=np.float32)
        correlation[0, 10] = 0.1
        correlation[0, 30:70:4] = 1.0
        with patch('relative_match.cv2.idft', return_value=correlation):
            matches = match_relative_candidates(scene[:, :128], scene[:, 10:], 0, 0, 20, 20)
        self.assertIn((10, 0), [(match['x'], match['y']) for match in matches])

    def test_rejects_unrelated_or_out_of_range_matches(self):
        rng = np.random.default_rng(12)
        reference = rng.integers(0, 256, (192, 192, 3), dtype=np.uint8)
        unrelated = rng.integers(0, 256, (192, 192, 3), dtype=np.uint8)
        self.assertEqual(match_relative_candidates(reference, unrelated, 0, 0, 32, 32), [])
        target = np.roll(reference, 20, axis=1)
        self.assertEqual(match_relative_candidates(reference, target, 0, 0, 5, 5), [])

    def test_rejects_even_local_pixel_disagreement(self):
        rng = np.random.default_rng(42)
        reference = rng.integers(0, 256, (128, 128, 3), dtype=np.uint8)
        target = reference.copy()
        target[17, 18, 0] ^= 255
        self.assertEqual(match_relative_candidates(reference, target, 0, 0, 10, 10), [])

    def test_api_returns_pixel_verified_candidates(self):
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
        matches = response.get_json()['matches']
        self.assertEqual([(m['x'], m['y']) for m in matches], [(0, 0)])


if __name__ == '__main__':
    unittest.main()
