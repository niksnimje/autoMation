import unittest
from unittest import mock

from trendscope import report


class VideoTableTests(unittest.TestCase):
    def test_video_table_shows_category_instead_of_views_per_subscribers(self):
        video = {
            "age_h": 1,
            "views": 120,
            "kind": "long",
            "vph": 120,
            "engagement": 1.5,
            "duration_s": 3600,
            "id": "video-id",
            "category": "News & Politics",
        }

        with mock.patch.object(report, "video_cell", return_value="<td>Video</td>"):
            table = report.video_table([video], 50)

        self.assertIn(">Category</th>", table)
        self.assertIn("News &amp; Politics", table)
        self.assertNotIn("Views ÷ Subs", table)
