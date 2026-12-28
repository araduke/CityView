import unittest

from create_tiles.alignment_graph import align_components, discard_disproved_edges, essential_bridges


class AlignmentGraphTest(unittest.TestCase):
    def test_resolves_consistent_cycles_and_disconnected_nodes(self):
        positions, components, conflicts = align_components(
            {'a', 'b', 'c', 'd'},
            [('a', 'b', 8, 2), ('a', 'c', 3, 5), ('b', 'c', -5, 3)],
        )
        self.assertEqual(positions['a'], (0, 0))
        self.assertEqual(positions['b'], (8, 2))
        self.assertEqual(positions['c'], (3, 5))
        self.assertEqual(components, [{'a', 'b', 'c'}, {'d'}])
        self.assertEqual(conflicts, [])

    def test_reports_inconsistent_cycle_without_averaging(self):
        _, _, conflicts = align_components(
            {'a', 'b', 'c'},
            [('a', 'b', 8, 2), ('a', 'c', 3, 5), ('b', 'c', -4, 3)],
        )
        self.assertTrue(conflicts)

    def test_discards_edge_disproved_by_two_independent_images(self):
        edges = [
            ('a', 'b', 9, 0), ('a', 'c', 4, 0), ('c', 'b', 4, 0),
            ('a', 'd', 3, 0), ('d', 'b', 5, 0),
        ]
        result = discard_disproved_edges({'a', 'b', 'c', 'd'}, edges)
        self.assertNotIn(('a', 'b', 9, 0), result)
        positions, components, conflicts = align_components({'a', 'b', 'c', 'd'}, result)
        self.assertEqual(positions['b'], (8, 0))
        self.assertEqual(len(components), 1)
        self.assertEqual(conflicts, [])

    def test_does_not_guess_which_single_triangle_edge_is_wrong(self):
        edges = [('a', 'b', 9, 0), ('a', 'c', 4, 0), ('c', 'b', 4, 0)]
        self.assertEqual(discard_disproved_edges({'a', 'b', 'c'}, edges), edges)

    def test_only_bridges_between_original_images_require_confirmation(self):
        edges = [('a', 'b', 1, 0), ('b', 'c', 1, 0), ('b', 'extra', 0, 1)]
        self.assertEqual(
            essential_bridges({'a', 'b', 'c', 'extra'}, edges, {'a', 'b', 'c'}),
            [('a', 'b'), ('b', 'c')],
        )
        edges.append(('a', 'c', 2, 0))
        self.assertEqual(
            essential_bridges({'a', 'b', 'c', 'extra'}, edges, {'a', 'b', 'c'}),
            [],
        )


if __name__ == '__main__':
    unittest.main()
