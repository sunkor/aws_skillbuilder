"""Unit tests for options.py: OPTIONS /products (the browser's CORS check)"""
from event_factory import options_event
from options import handler


def test_allows_cross_site_requests():
    """Browsers block other sites from calling the API unless these headers allow it."""
    response = handler(options_event(), None)

    assert response['statusCode'] == 200
    headers = response['headers']
    assert headers['Access-Control-Allow-Origin'] == '*'
    for method in ['GET', 'POST', 'PUT']:  # the methods the stack defines
        assert method in headers['Access-Control-Allow-Methods']
    assert 'Content-Type' in headers['Access-Control-Allow-Headers']  # needed to send JSON
