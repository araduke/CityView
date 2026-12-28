import unittest
from types import SimpleNamespace
from unittest.mock import patch

import create_tiles_flow


class Future:
    def __init__(self, value):
        self.value = value

    def result(self):
        return self.value


def resolve(value):
    if isinstance(value, Future):
        return value.result()
    if isinstance(value, list):
        return [resolve(item) for item in value]
    return value


class FakeTask:
    def __init__(self, function):
        self.function = function

    def with_options(self, **kwargs):
        return self

    def submit(self, **kwargs):
        return Future(self.function(**{key: resolve(value) for key, value in kwargs.items()}))


class FlowAlignmentTest(unittest.TestCase):
    def test_tile_cut_receives_solved_coordinates(self):
        params = SimpleNamespace(
            map_id=1, map_size=SimpleNamespace(x=2, y=2), delta=2,
            adjusted_paksize=4, tile_size=8, tile_group_size=1, max_z=1,
            tile_quality_max_zoom=90, tile_quality_other=80,
            capture=SimpleNamespace(image_width=8, image_height=8,
                                    margin_width=0, margin_height=0),
        )
        areas = [[{'x': 0, 'y': 0, 'area_id': 0}],
                 [{'x': 1, 'y': 0, 'area_id': 1}]]
        cuts = []

        def capture_group(params, tasks):
            return {f"x{a['x']}_y{a['y']}": {'path': '/shot', 'screenshot_id': '1'}
                    for a in tasks}

        def match(params, pairs, capture_results):
            self.assertEqual(pairs, [((0, 0), (1, 0))])
            return [((0, 0), (1, 0), 3, 1)]

        def align(params, capture_results, edge_results):
            self.assertEqual(edge_results, [[((0, 0), (1, 0), 3, 1)]])
            return {'x0_y0': {'x': 0, 'y': 0}, 'x1_y0': {'x': 3, 'y': 1}}

        def cut(**kwargs):
            cuts.extend(kwargs['estimate_results'])
            return {}

        with (
            patch.object(create_tiles_flow, 'CaptureStrategy') as strategy,
            patch.object(create_tiles_flow, 'capture_g', FakeTask(capture_group)),
            patch.object(create_tiles_flow, 'match_group', FakeTask(match)),
            patch.object(create_tiles_flow, 'align_all', FakeTask(align)),
            patch.object(create_tiles_flow, 'clear_derived_tiles'),
            patch.object(create_tiles_flow, 'tile_cut_g', FakeTask(cut)),
            patch.object(create_tiles_flow, 'tile_merge_g', FakeTask(lambda **kwargs: {})),
            patch.object(create_tiles_flow, 'tile_compress_g', FakeTask(lambda **kwargs: True)),
            patch.object(create_tiles_flow, 'create_panel', FakeTask(lambda **kwargs: None)),
        ):
            strategy.return_value.generate_capture_areas_groups.return_value = areas
            create_tiles_flow.create_tiles_main(params)

        self.assertTrue(any(group.get('x1_y0') == {'x': 3, 'y': 1} for group in cuts))

    def test_alignment_failure_does_not_remove_existing_tiles(self):
        params = SimpleNamespace(
            map_size=SimpleNamespace(x=1, y=1), delta=2, adjusted_paksize=4,
            capture=SimpleNamespace(image_width=8, image_height=8),
        )
        area = [[{'x': 0, 'y': 0, 'area_id': 0}]]

        def fail_alignment(**kwargs):
            raise ValueError('ambiguous alignment')

        with (
            patch.object(create_tiles_flow, 'CaptureStrategy') as strategy,
            patch.object(create_tiles_flow, 'capture_g', FakeTask(lambda **kwargs: {})),
            patch.object(create_tiles_flow, 'align_all', FakeTask(fail_alignment)),
            patch.object(create_tiles_flow, 'clear_derived_tiles') as clear,
        ):
            strategy.return_value.generate_capture_areas_groups.return_value = area
            with self.assertRaisesRegex(ValueError, 'ambiguous alignment'):
                create_tiles_flow.create_tiles_main(params)
            clear.assert_not_called()


if __name__ == '__main__':
    unittest.main()
