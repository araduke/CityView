import unittest
from types import SimpleNamespace
from unittest.mock import patch

from create_tiles.tasks.tile_cut_g import tile_cut_g


class TileCutOrderTest(unittest.TestCase):
    def test_adjacent_groups_use_same_overlap_order(self):
        params = SimpleNamespace(
            map_id=1,
            tile_group_size=1,
            max_z=1,
            capture=SimpleNamespace(
                margin_width=0, margin_height=0, image_width=100, image_height=100
            ),
        )
        area_a = {'x': 1, 'y': 0}
        area_b = {'x': 2, 'y': 0}
        captures = [{'x1_y0': {'path': '/a.png'}, 'x2_y0': {'path': '/b.png'}}]
        estimates = [{'x1_y0': {'x': 0, 'y': 0}, 'x2_y0': {'x': 0, 'y': 0}}]
        tile_images = []

        def capture_cut(**kwargs):
            tile_images.append([image['path'] for image in kwargs['images']])

        with (
            patch('create_tiles.tasks.tile_cut_g.get_session'),
            patch('create_tiles.tasks.tile_cut_g.close_session'),
            patch('create_tiles.tasks.tile_cut_g.tile_cut', side_effect=capture_cut),
            patch('create_tiles.tasks.tile_cut_g.map_tile_to_screen_coord',
                  side_effect=lambda params, x, y, z: (x * 10, y * 10)),
        ):
            tile_cut_g.fn(params, 0, 0, [area_b, area_a], captures, estimates)
            tile_cut_g.fn(params, 1, 0, [area_a, area_b], captures, estimates)

        self.assertEqual(tile_images, [['/a.png', '/b.png'], ['/a.png', '/b.png']])

    def test_missing_alignment_is_not_silently_skipped(self):
        params = SimpleNamespace()
        with (
            patch('create_tiles.tasks.tile_cut_g.get_session'),
            patch('create_tiles.tasks.tile_cut_g.close_session'),
        ):
            with self.assertRaisesRegex(ValueError, 'Missing aligned coordinates'):
                tile_cut_g.fn(params, 0, 0, [{'x': 1, 'y': 0}], [], [])


if __name__ == '__main__':
    unittest.main()
