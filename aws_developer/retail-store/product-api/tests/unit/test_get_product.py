"""Unit tests for get_product.py: GET /products/{id}

The database function is mocked, so these only test what the handler does: read
the id from the event, and turn the result into an HTTP response.
"""
from decimal import Decimal
from unittest.mock import patch

import pytest

from event_factory import api_gateway_event, assert_error, body_of, get_product_event
from get_product import handler


@pytest.fixture
def mock_db():
    """Replaces products_db.get_product for the duration of a test."""
    with patch('dynamo_db.products_db.get_product') as mock:
        yield mock


def test_returns_product(mock_db):
    """The id in the URL is looked up, and the product is returned as JSON."""
    mock_db.return_value = {'id': 'prod_1', 'price': Decimal('199.99')}

    response = handler(get_product_event('prod_1'), None)

    assert response['statusCode'] == 200
    assert body_of(response) == {'id': 'prod_1', 'price': 199.99}
    mock_db.assert_called_once_with('prod_1')


def test_unknown_id_returns_404(mock_db):
    """The database returns None for an unknown id, which the client sees as a 404."""
    mock_db.return_value = None

    assert_error(handler(get_product_event('nonexistent'), None), 404, 'Product not found')


def test_missing_id_returns_400(mock_db):
    """With no path parameters (API Gateway sends None), the database isn't called."""
    response = handler(api_gateway_event('GET', '/products'), None)

    assert_error(response, 400, 'Product id is required')
    mock_db.assert_not_called()


def test_database_failure_returns_500(mock_db):
    """An unexpected error becomes a 500 response instead of crashing the Lambda."""
    mock_db.side_effect = RuntimeError('database down')

    assert_error(handler(get_product_event('prod_1'), None), 500, 'Internal server error')
