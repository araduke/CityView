import unittest

from create_tiles.alignment_graph import place_images


class AlignmentGraphTest(unittest.TestCase):
    def test_non_origin_start_is_rebased_to_origin_screenshot(self):
        a, b, c = (0, 0), (1, 0), (2, 0)
        hints = {a: (0, 0), b: (10, 0), c: (20, 0)}
        edges = [(a, b, 10, 0), (b, c, 10, 0)]
        positions, conflict = place_images(
            hints, edges, hints, (100, 100),
            lambda first, second, dx, dy: (dx, dy) == (
                hints[second][0] - hints[first][0],
                hints[second][1] - hints[first][1],
            ),
            max_attempts=100,
            start=c,
        )
        self.assertIsNone(conflict)
        self.assertEqual(positions, hints)

    def test_backtracks_when_first_exact_choice_conflicts_with_later_image(self):
        a, b, c = (0, 0), (0, 1), (1, 0)
        hints = {a: (0, 0), b: (10, 0), c: (20, 0)}
        edges = [(a, b, 9, 0), (a, b, 10, 0),
                 (a, c, 20, 0), (b, c, 11, 0)]
        allowed = {
            (a, b): {(9, 0), (10, 0)},
            (a, c): {(20, 0)},
            (b, c): {(11, 0)},
        }
        checked = []

        def verify(first, second, dx, dy):
            checked.append((first, second, dx, dy))
            if (first, second) in allowed:
                return (dx, dy) in allowed[first, second]
            return (-dx, -dy) in allowed[second, first]

        positions, conflict = place_images(
            hints, edges, hints, (100, 100), verify, max_attempts=100
        )
        self.assertIsNone(conflict)
        self.assertEqual(positions[b], (9, 0))
        self.assertIn((b, c, 10, 0), checked)

    def test_disconnected_image_is_not_accepted_without_overlap(self):
        a, b = (0, 0), (1, 0)
        hints = {a: (0, 0), b: (100, 0)}
        positions, conflict = place_images(
            hints, [], hints, (10, 10), lambda *_: True, max_attempts=10
        )
        self.assertIsNone(positions)
        self.assertEqual(set(conflict), {a, b})

    def test_tiny_overlap_does_not_establish_a_connection(self):
        a, b = (0, 0), (1, 0)
        hints = {a: (0, 0), b: (99, 0)}
        positions, conflict = place_images(
            hints, [], hints, (100, 100), lambda *_: True, max_attempts=10
        )
        self.assertIsNone(positions)
        self.assertEqual(set(conflict), {a, b})

    def test_search_limit_requests_another_reference_instead_of_accepting(self):
        a, b, c = (0, 0), (0, 1), (1, 0)
        hints = {a: (0, 0), b: (1, 0), c: (2, 0)}
        positions, conflict = place_images(
            hints, [], hints, (10, 10), lambda *_: True, max_attempts=1
        )
        self.assertIsNone(positions)
        self.assertIsNotNone(conflict)

    def test_selects_candidate_consistent_with_all_neighbours(self):
        a, b, c = (0, 0), (1, 0), (0, 1)
        hints = {a: (0, 0), b: (10, 0), c: (0, 10)}
        edges = [(a, b, 9, 0), (a, b, 10, 0),
                 (a, c, 0, 10), (b, c, -9, 10)]
        allowed = {
            (a, b): {(9, 0), (10, 0)},
            (a, c): {(0, 10)},
            (b, c): {(-9, 10)},
        }

        def verify(first, second, dx, dy):
            if (first, second) in allowed:
                return (dx, dy) in allowed[first, second]
            return (-dx, -dy) in allowed[second, first]

        positions, conflict = place_images(
            hints, edges, hints, (100, 100), verify, max_attempts=100
        )
        self.assertIsNone(conflict)
        self.assertEqual(positions, {a: (0, 0), b: (9, 0), c: (0, 10)})

    def test_checks_overlaps_even_when_pair_has_no_initial_match(self):
        a, b, c = (0, 0), (1, 0), (0, 1)
        hints = {a: (0, 0), b: (10, 0), c: (0, 10)}
        edges = [(a, b, 10, 0), (a, c, 0, 10)]
        positions, conflict = place_images(
            hints, edges, hints, (100, 100),
            lambda first, second, dx, dy: False,
            max_attempts=100,
        )
        self.assertIsNone(positions)
        self.assertEqual(set(conflict), {b, c})

if __name__ == '__main__':
    unittest.main()
