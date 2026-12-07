"""Unit tests for dynamo_db/response_utils.py: the response format API Gateway expects"""
import json
from decimal import Decimal

import pytest

from dynamo_db.response_utils import create_error_response, create_success_response

HEADERS = {'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*'}


def test_success_response():
    """The data becomes a JSON string. API Gateway rejects a body that's a dict."""
    response = create_success_response(201, {'id': 'prod_1'})

    assert response == {'statusCode': 201, 'headers': HEADERS, 'body': '{"id": "prod_1"}'}


def test_error_response():
    """Errors share one format. They need the CORS header too, or browsers hide them."""
    response = create_error_response(404, 'Not found')

    assert response == {'statusCode': 404, 'headers': HEADERS, 'body': '{"error": "Not found"}'}


def test_decimals_become_json_numbers():
    """DynamoDB returns numbers as Decimal, which json can't convert by itself."""
    response = create_success_response(200, {'price': Decimal('79.99')})

    assert json.loads(response['body']) == {'price': 79.99}


def test_unsupported_types_are_rejected():
    """Other types raise an error, rather than sending the client something wrong."""
    with pytest.raises(TypeError, match='not JSON serializable'):
        create_success_response(200, {'value': object()})
