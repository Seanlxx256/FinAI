from datetime import date
import hashlib
import unittest

from d2d.content.official_article import analyze,VERSION
from d2d.content.parse import parse_document
from d2d.us_discovery import _issuer_publication

URL='https://issuer.test/news/record'
BODY=('<div class="module_body"><p>The board of directors declared a quarterly cash dividend on the common shares. '
      'The amount is one dollar per common share and payment is expected during the first quarter. '
      'Details of shareholder eligibility and the scheduled payment are included in this announcement.</p></div>')

def markup(body=BODY,canonical=URL):
    return ('<html><head><link rel="canonical" href="'+canonical+'"/><title>Official release</title></head><body>'
            '<aside>{{Stock}} {{Prev}} {{Close}}</aside><main class="module-news-details">'
            '<span class="module_date-text">January 9, 2032</span>'+body+
            '<aside><span class="module_date-text">July 1, 2003</span>Unrelated old story</aside></main></body></html>')

class ScopedPublisherArticleTests(unittest.TestCase):
    def parse(self,html,code=200):return parse_document(html.encode(),url=URL,content_type='text/html',http_status=code)
    def test_real_article_separated_from_navigation_preserves_bytes_and_publication(self):
        html=markup();result=self.parse(html)
        self.assertEqual((result['quality_status'],result['parser_version']),('ok',VERSION))
        self.assertEqual(result['content_hash'],hashlib.sha256(html.encode()).hexdigest())
        self.assertNotIn('Unrelated',result['text']);self.assertNotIn('{{',result['text'])
        self.assertEqual(_issuer_publication(html.encode(),URL),(date(2032,1,9),'publisher article date header'))
    def test_blocked_shell_ambiguous_body_and_mismatched_publisher_identity_stay_closed(self):
        for html in [markup(BODY+BODY),markup('<p>{{Amount}}</p>'),markup(canonical='https://other.test/news/record')]:
            self.assertEqual(self.parse(html)['quality_status'],'template_shell')
        self.assertEqual(self.parse(markup(),403)['quality_status'],'http_error')
        self.assertEqual(self.parse(markup().replace('Official release','Checking your browser'))['quality_status'],'access_challenge')
    def test_conflicting_metadata_prevents_window_assignment(self):
        html=markup().replace('</head>','<meta property="article:published_time" content="2032-01-02"></head>')
        self.assertEqual(_issuer_publication(html.encode(),URL),(None,'publisher_dates_disagree'))

    def test_scoped_date_header_survives_invalid_machine_timestamp(self):
        html=markup().replace('<span class="module_date-text">January 9, 2032</span>',
                              '<time class="article-time" datetime="2032-01-109 12:01">January 9, 2032</time>')
        self.assertEqual(_issuer_publication(html.encode(),URL),(date(2032,1,9),'publisher article date header'))
        conflict=html.replace('2032-01-109 12:01','2032-01-10 12:01')
        self.assertEqual(_issuer_publication(conflict.encode(),URL),(None,'publisher_dates_disagree'))

    def test_generic_date_class_only_has_authority_inside_press_release_header(self):
        html=(f'<link rel="canonical" href="{URL}"><div class="press-release-page-header">'
              '<p class="cardText date">January 9, 2032</p></div><div class="date">January 10, 2032</div>')
        self.assertEqual(_issuer_publication(html.encode(),URL),(date(2032,1,9),'publisher article date header'))
        article=html.replace('<div class="press-release-page-header">','<div data-component-name="ArticleHero">')
        article=article.replace('<p class="cardText date">January 9, 2032</p>',
                                '<time datetime="2032-01-09T00:00:00Z">January 9, 2032</time>')
        self.assertEqual(_issuer_publication(article.encode(),URL),(date(2032,1,9),'publisher article date header'))
