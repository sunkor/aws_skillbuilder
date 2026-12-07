"""Unit tests for update_product.py: PUT /products/{id}

The database function is mocked, so these only test what the handler does: parse
and validate the id and body, and turn the result into an HTTP response.
The validation rules themselves are tested in test_product_schema.py.
"""
from decimal import Decimal
from unittest.mock import patch

import pytest

from event_factory import USER_ARN, api_gateway_event, assert_error, body_of, update_product_event
from update_product import handler


@pytest.fixture
def mock_db():
    """Replaces the database function for the duration of a test.

    The handler does "from dynamo_db.products_db import update_product", which gives
    it its own reference, so that's the one to patch: not dynamo_db.products_db.
    """
    with patch('update_product.update_product') as mock:
        mock.return_value = {'id': 'prod_1'}
        yield mock


# --- Success ---------------------------------------------------------------

def test_returns_updated_product(mock_db, product_input):
    """The id, fields and caller reach the database, and its result is returned."""
    mock_db.return_value = {'id': 'prod_1', 'price': Decimal('79.99')}

    response = handler(update_product_event('prod_1', product_input), None)

    assert response['statusCode'] == 200
    assert body_of(response) == {'id': 'prod_1', 'price': 79.99}
    # The price must be a Decimal, because DynamoDB rejects floats
    mock_db.assert_called_once_with(
        'prod_1', {**product_input, 'price': Decimal('79.99')}, USER_ARN)


def test_id_in_body_is_ignored(mock_db, product_input):
    """The URL decides which product is updated. An id in the body has no effect."""
    handler(update_product_event('prod_1', {**product_input, 'id': 'prod_2'}), None)

    product_id, fields, _ = mock_db.call_args.args
    assert product_id == 'prod_1'
    assert 'id' not in fields


@pytest.mark.xfail(strict=True, reason=(
    'Known bug: API Gateway sends userArn as None, so the "unknown" default is never used'))
def test_unauthenticated_user_is_unknown(mock_db, product_input):
    """Without authentication (how the stack is set up), the audit user is 'unknown'."""
    handler(update_product_event('prod_1', product_input, user_arn=None), None)

    assert mock_db.call_args.args[2] == 'unknown'


# --- Errors ----------------------------------------------------------------

def test_missing_id_returns_400(mock_db, product_input):
    """Without an id there is nothing to update, so the database isn't called."""
    event = api_gateway_event('PUT', '/products', path_parameters={}, body=product_input)

    assert_error(handler(event, None), 400, 'Product id is required')
    mock_db.assert_not_called()


@pytest.mark.parametrize('body', [None, '', '{not json'])
def test_invalid_json_returns_400(mock_db, body):
    """A missing or malformed body is the client's mistake: 400, not 500."""
    assert_error(handler(update_product_event('prod_1', body), None), 400, 'must be valid JSON')
    mock_db.assert_not_called()


@pytest.mark.xfail(strict=True, reason='Known bug: returns 500')
def test_body_not_an_object_returns_400(mock_db):
    """Valid JSON that isn't an object, such as a list, is rejected."""
    response = handler(update_product_event('prod_1', []), None)

    assert_error(response, 400, 'must be a JSON object')


def test_validation_failure_returns_400(mock_db, product_input):
    """The error names every invalid field, and nothing is saved."""
    body = {**product_input, 'title': '', 'category': 'Invalid', 'price': -10}

    response = handler(update_product_event('prod_1', body), None)

    assert_error(response, 400, 'Validation failed', 'title', 'category', 'price')
    mock_db.assert_not_called()


def test_unknown_id_returns_404(mock_db, product_input):
    """products_db raises ValueError for an unknown id, which becomes a 404."""
    mock_db.side_effect = ValueError('does not exist')

    response = handler(update_product_event('nonexistent', product_input), None)

    assert_error(response, 404, 'does not exist')


def test_database_failure_returns_500(mock_db, product_input):
    """An unexpected error becomes a 500 response instead of crashing the Lambda."""
    mock_db.side_effect = RuntimeError('database down')

    response = handler(update_product_event('prod_1', product_input), None)

    assert_error(response, 500, 'Internal server error')
