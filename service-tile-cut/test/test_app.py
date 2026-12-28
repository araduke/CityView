import unittest
from unittest.mock import patch

from PIL import Image

from app import app


class TileCutFailureTest(unittest.TestCase):
    def test_failed_screenshot_does_not_save_partial_tile(self):
        image = Image.new('RGB', (32, 32), 'red')
        with (
            patch('app.download_image', side_effect=[image, OSError('download failed')]),
            patch('app.upload_tile') as upload,
        ):
            response = app.test_client().post('/cut', json={
                'images': [
                    {'path': '/a.png', 'x': 0, 'y': 0},
                    {'path': '/b.png', 'x': 0, 'y': 0},
                ],
                'cut_area': {'x': 0, 'y': 0},
                'output_path': '/tile.png',
            })
        self.assertEqual(response.status_code, 500)
        upload.assert_not_called()


if __name__ == '__main__':
    unittest.main()
