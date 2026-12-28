import random
import unittest

import cv2

from app import estimate_translation


class EstimateTranslationTest(unittest.TestCase):
    def test_uses_consensus_instead_of_outlier_matches(self):
        rng = random.Random(7)
        target_keypoints = []
        reference_keypoints = []
        matches = []
        expected_dx, expected_dy = 12.5, -4.25

        for index in range(30):
            x = rng.uniform(10, 500)
            y = rng.uniform(10, 300)
            target_keypoints.append(cv2.KeyPoint(x, y, 1))
            reference_keypoints.append(
                cv2.KeyPoint(x + expected_dx, y + expected_dy, 1)
            )
            matches.append(cv2.DMatch(index, index, 0.1))

        for index in range(30, 45):
            x = rng.uniform(10, 500)
            y = rng.uniform(10, 300)
            target_keypoints.append(cv2.KeyPoint(x, y, 1))
            reference_keypoints.append(
                cv2.KeyPoint(rng.uniform(10, 500), rng.uniform(10, 300), 1)
            )
            matches.append(cv2.DMatch(index, index, 0.2))

        result = estimate_translation(target_keypoints, reference_keypoints, matches)

        self.assertIsNotNone(result)
        self.assertAlmostEqual(result['dx'], expected_dx, places=1)
        self.assertAlmostEqual(result['dy'], expected_dy, places=1)
        self.assertGreaterEqual(result['inlier_count'], 25)

    def test_rejects_too_few_matches_to_establish_consensus(self):
        keypoints = [cv2.KeyPoint(float(index), float(index), 1) for index in range(7)]
        matches = [cv2.DMatch(index, index, 0.1) for index in range(7)]

        self.assertIsNone(estimate_translation(keypoints, keypoints, matches))


if __name__ == '__main__':
    unittest.main()
