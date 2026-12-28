import unittest
from unittest.mock import Mock

from create_tiles.tasks.capture_g import get_screenshot_by_tile


class ScreenshotCacheTest(unittest.TestCase):
    def test_queries_existing_screenshot_using_query_parameters(self):
        session = Mock()
        session.get.return_value.json.return_value = {'id': 42}
        self.assertEqual(get_screenshot_by_tile(7, 3, 5, session), {'id': 42})
        session.get.assert_called_once_with(
            'http://backend:8002/api/screenshots/by_tile',
            params={'map_id': 7, 'x': 3, 'y': 5},
        )
        session.get.return_value.raise_for_status.assert_called_once()


if __name__ == '__main__':
    unittest.main()
