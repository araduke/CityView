import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from create_tiles.tasks.alignment import clear_derived_tiles, closest_pair, solve_alignment


class AlignmentTest(unittest.TestCase):
    def setUp(self):
        self.params = SimpleNamespace(
            map_id=12,
            map_size=SimpleNamespace(x=20, y=20),
            capture=SimpleNamespace(image_width=100, image_height=100),
        )

    def test_additional_capture_connects_unmatched_screenshots(self):
        captures = {(0, 0): {'path': '/a'}, (8, 0): {'path': '/b'}}
        extra_capture = Mock()

        def fake_match(params, first, second, captures, session):
            return (first, second, second[0] - first[0], second[1] - first[1])

        with (
            patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                  side_effect=lambda params, x, y: (x, y)),
            patch('create_tiles.tasks.alignment.match_pair', side_effect=fake_match),
        ):
            result = solve_alignment(self.params, captures, [], Mock(), extra_capture)

        self.assertEqual(extra_capture.call_count, 2)
        first_capture = extra_capture.call_args_list[0].kwargs
        self.assertEqual((first_capture['x'], first_capture['y']), (2, 0))
        self.assertEqual(result, {'x0_y0': {'x': 0, 'y': 0}, 'x8_y0': {'x': 8, 'y': 0}})

    def test_unresolvable_conflict_fails_after_additional_captures(self):
        params = SimpleNamespace(
            map_id=12, map_size=SimpleNamespace(x=3, y=3),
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
            patch('create_tiles.tasks.alignment.match_pair', return_value=None),
        ):
            with self.assertRaisesRegex(ValueError, 'Unable to resolve screenshot alignment'):
                solve_alignment(params, captures, edges, Mock(), extra_capture)
        extra_capture.assert_called()

    def test_unmatched_bridge_is_not_used_as_a_fake_anchor(self):
        captures = {(0, 0): {'path': '/a'}, (8, 0): {'path': '/b'}}
        extra_capture = Mock()

        def fake_match(params, first, second, captures, session):
            if second == (2, 0):
                return None
            return (first, second, second[0] - first[0], second[1] - first[1])

        with (
            patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                  side_effect=lambda params, x, y: (x, y)),
            patch('create_tiles.tasks.alignment.match_pair', side_effect=fake_match),
        ):
            result = solve_alignment(self.params, captures, [], Mock(), extra_capture)

        self.assertEqual(extra_capture.call_count, 3)
        self.assertNotIn((2, 0), captures)
        self.assertEqual(result['x8_y0'], {'x': 8, 'y': 0})

    def test_additional_capture_can_disprove_conflicting_match(self):
        captures = {(0, 0): {'path': '/a'}, (8, 0): {'path': '/b'},
                    (4, 4): {'path': '/c'}}
        edges = [((0, 0), (8, 0), 9, 0), ((0, 0), (4, 4), 4, 4),
                 ((4, 4), (8, 0), 4, -4)]
        extra_capture = Mock()

        def fake_match(params, first, second, captures, session):
            return (first, second, second[0] - first[0], second[1] - first[1])

        with (
            patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                  side_effect=lambda params, x, y: (x, y)),
            patch('create_tiles.tasks.alignment.match_pair', side_effect=fake_match),
        ):
            result = solve_alignment(self.params, captures, edges, Mock(), extra_capture)

        extra_capture.assert_called()
        self.assertEqual(result['x8_y0'], {'x': 8, 'y': 0})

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

    def test_selects_nearest_screenshots_from_different_components(self):
        components = [{(0, 0), (5, 5)}, {(7, 5)}, {(20, 20)}]
        with patch('create_tiles.tasks.alignment.game_tile_to_screen_lefttop_coord',
                   side_effect=lambda params, x, y: (x, y)):
            self.assertEqual(closest_pair(self.params, components), ((5, 5), (7, 5)))


if __name__ == '__main__':
    unittest.main()
