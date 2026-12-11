"""Injected as sitecustomize only in an isolated fixture subprocess."""

from playwright.sync_api import Page
import os
from pathlib import Path
from urllib.parse import urlsplit
original = Page.goto
def offline_goto(page, url, **kwargs):
    if not hasattr(page, '_fixture_ready'):
        page.context.set_offline(True)
        def serve(route):
            url = route.request.url
            with Path(os.environ['FIXTURE_REQUESTS']).open('a') as stream:
                print(url, file=stream)
            if urlsplit(url).hostname != 'www.google.com':
                route.abort()
                return
            if '/maps/place/' in url:
                html = '''<h1>Nhà hàng Test</h1><button jsaction="pane.rating.category">Restaurant</button>
                <button data-item-id="address">Địa chỉ thử</button><button data-item-id="phone">0912345678</button>
                <a data-item-id="authority" href="https://fixture.invalid/">Website</a>
                <div role="img" aria-label="4.5 stars"></div>'''
            else:
                html = '<div role="feed"><a href="https://www.google.com/maps/place/Test/?query_place_id=TEST01">Test</a></div>'
            route.fulfill(body=html, content_type='text/html; charset=utf-8')
        page.route('**/*',serve)
        page._fixture_ready=True
    return original(page,url,**kwargs)
Page.goto = offline_goto
