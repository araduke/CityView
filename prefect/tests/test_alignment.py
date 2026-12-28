import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from create_tiles.tasks.alignment import clear_derived_tiles, match_pair, solve_alignment, verify_pair


class AlignmentTest(unittest.TestCase):
    def setUp(self):
        self.params = SimpleNamespace(
            map_id=12,
            delta=4,
            map_size=SimpleNamespace(x=20, y=20),
            capture=SimpleNamespace(image_width=100, image_height=100),
        )

    def test_match_pair_retains_all_verified_candidates(self):
        self.params.capture.margin_width = self.params.capture.margin_height = 10
        session = Mock()
        session.post.return_value.json.return_value = {
            'matches': [{'x': 7, 'y': 0}, {'x': 8, 'y': 0}]
        }
        captures = {(0, 0): {'path': '/a'}, (8, 0): {'path': '/b'}}
        with patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                   side_effect=lambda params, x, y: (x, y)):
            edges = match_pair(self.params, (0, 0), (8, 0), captures, session)
        self.assertEqual(edges, [((0, 0), (8, 0), 7, 0), ((0, 0), (8, 0), 8, 0)])

    def test_unexpected_nonoverlap_is_not_treated_as_a_match(self):
        session = Mock()
        session.post.return_value.json.return_value = {'matches': None}
        captures = {(0, 0): {'path': '/a'}, (8, 0): {'path': '/b'}}
        with self.assertRaisesRegex(ValueError, 'Expected overlapping screenshots'):
            verify_pair((0, 0), (8, 0), 8, 0, captures, session)

    def test_unmatched_screenshots_can_be_placed_if_pixels_agree(self):
        captures = {(0, 0): {'path': '/a'}, (8, 0): {'path': '/b'}}
        extra_capture = Mock()

        with (
            patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                  side_effect=lambda params, x, y: (x, y)),
            patch('create_tiles.tasks.alignment.verify_pair', return_value=True),
        ):
            result = solve_alignment(self.params, captures, [], Mock(), extra_capture)

        extra_capture.assert_not_called()
        self.assertEqual(result, {'x0_y0': {'x': 0, 'y': 0}, 'x8_y0': {'x': 8, 'y': 0}})

    def test_unresolvable_conflict_fails_after_additional_captures(self):
        params = SimpleNamespace(
            map_id=12, delta=4, map_size=SimpleNamespace(x=3, y=3),
            capture=SimpleNamespace(image_width=100, image_height=100),
        )
        captures = {(0, 0): {'path': '/a'}, (2, 0): {'path': '/b'},
                    (0, 2): {'path': '/c'}}
        edges = [((0, 0), (2, 0), 2, 0), ((0, 0), (0, 2), 0, 2),
                 ((2, 0), (0, 2), 0, 2)]
        extra_capture = Mock()
        with (
            patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                  side_effect=lambda params, x, y: (x, y)),
            patch('create_tiles.tasks.alignment.match_pair', return_value=[]),
            patch('create_tiles.tasks.alignment.verify_pair', return_value=False),
        ):
            with self.assertRaisesRegex(ValueError, 'Unable to resolve screenshot alignment'):
                solve_alignment(params, captures, edges, Mock(), extra_capture)
        extra_capture.assert_called()

    def test_unmatched_bridge_is_not_used_as_a_fake_anchor(self):
        params = SimpleNamespace(
            map_id=12, delta=4, map_size=SimpleNamespace(x=3, y=1),
            capture=SimpleNamespace(image_width=100, image_height=100),
        )
        captures = {(0, 0): {'path': '/a'}, (2, 0): {'path': '/b'}}
        extra_capture = Mock()
        with (
            patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                  side_effect=lambda params, x, y: (x, y)),
            patch('create_tiles.tasks.alignment.match_pair', return_value=[]),
            patch('create_tiles.tasks.alignment.verify_pair', return_value=False),
        ):
            with self.assertRaisesRegex(ValueError, 'Unable to resolve screenshot alignment'):
                solve_alignment(params, captures, [], Mock(), extra_capture)
        extra_capture.assert_called()
        self.assertEqual(set(captures), {(0, 0), (2, 0)})

    def test_consistent_candidate_is_preferred_over_conflicting_match(self):
        captures = {(0, 0): {'path': '/a'}, (8, 0): {'path': '/b'},
                    (4, 4): {'path': '/c'}}
        edges = [((0, 0), (8, 0), 9, 0), ((0, 0), (4, 4), 4, 4),
                 ((4, 4), (8, 0), 4, -4)]
        extra_capture = Mock()

        def fake_match(params, first, second, captures, session):
            return [(first, second, second[0] - first[0], second[1] - first[1])]

        with (
            patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                  side_effect=lambda params, x, y: (x, y)),
            patch('create_tiles.tasks.alignment.match_pair', side_effect=fake_match),
            patch('create_tiles.tasks.alignment.verify_pair',
                  side_effect=lambda first, second, dx, dy, captures, session:
                  (dx, dy) == (second[0] - first[0], second[1] - first[1])),
        ):
            result = solve_alignment(self.params, captures, edges, Mock(), extra_capture)

        extra_capture.assert_not_called()
        self.assertEqual(result['x8_y0'], {'x': 8, 'y': 0})

    def test_additional_capture_can_propose_an_alternative_position(self):
        a, b = (0, 0), (8, 0)
        captures = {a: {'path': '/a'}, b: {'path': '/b'}}
        extra_capture = Mock()

        def verify(first, second, dx, dy, captures, session):
            position = {a: (0, 0), b: (9, 0), (2, 0): (2, 0)}
            return (dx, dy) == tuple(
                position[second][i] - position[first][i] for i in range(2)
            )

        def match(params, first, second, captures, session):
            actual_x = {a: 0, b: 9, (2, 0): 2}
            return [(first, second, actual_x[second] - actual_x[first], 0)]

        with (
            patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                  side_effect=lambda params, x, y: (x, y)),
            patch('create_tiles.tasks.alignment.match_pair', side_effect=match),
            patch('create_tiles.tasks.alignment.verify_pair', side_effect=verify),
        ):
            result = solve_alignment(self.params, captures, [], Mock(), extra_capture)
        extra_capture.assert_called_once()
        self.assertEqual(result['x8_y0'], {'x': 9, 'y': 0})

    def test_only_old_derived_tile_directories_are_removed(self):
        session = Mock()
        session.delete.return_value.status_code = 204
        clear_derived_tiles(12, session)
        urls = [call.args[0] for call in session.delete.call_args_list]
        self.assertEqual(
            urls,
            ['http://storage/images/rawtiles/12/', 'http://storage/images/tiles/12/'],
        )
        self.assertEqual(session.delete.return_value.raise_for_status.call_count, 2)

if __name__ == '__main__':
    unittest.main()
