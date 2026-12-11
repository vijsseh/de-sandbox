import re
import unittest
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1] / 'ansible/templates/nginx-jupyterhub.conf.j2'


class SparkIframeTests(unittest.TestCase):
    def test_spark_route_has_portal_only_frame_policy(self):
        text = TEMPLATE.read_text()
        match = re.search(r'location ~ (\S+) \{([^}]+)\}', text)
        self.assertIsNotNone(match, 'Spark UI needs a dedicated proxy location')
        pattern, directives = match.groups()
        for path in ('/user/alice/proxy/4040/jobs/', '/user/bob/proxy/4040/static/app.js',
                     '/user/alice/named/proxy/4040/jobs/'):
            self.assertRegex(path, pattern)
        for path in ('/user/alice/lab', '/hub/login', '/user/alice/proxy/8080/',
                     '/user/alice/proxy/40401/'):
            self.assertNotRegex(path, pattern)
        self.assertIn('proxy_hide_header X-Frame-Options;', directives)
        self.assertIn('proxy_hide_header Content-Security-Policy;', directives)
        self.assertIn('add_header Content-Security-Policy "frame-ancestors \'self\' https://dataengineerlab.online" always;', directives)
        self.assertIn('proxy_pass http://127.0.0.1:8000;', directives)
        self.assertIn('proxy_set_header X-Forwarded-Proto https;', directives)
        self.assertEqual(text.count('proxy_hide_header X-Frame-Options;'), 1)


if __name__ == '__main__':
    unittest.main()
