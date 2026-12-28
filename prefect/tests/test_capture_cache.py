import unittest
from unittest.mock import Mock

import requests

from create_tiles.tasks.capture_g import get_screenshot_by_tile
from create_tiles.utils import check_exists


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

    def test_storage_errors_are_not_treated_as_missing_screenshots(self):
        session = Mock()
        session.head.return_value.status_code = 503
        session.head.return_value.raise_for_status.side_effect = requests.HTTPError('unavailable')
        with self.assertRaises(requests.HTTPError):
            check_exists('/images/screenshots/7/x3_y5.png', session)


if __name__ == '__main__':
    unittest.main()
