"""Unit tests for query_products.py: GET /products and GET /products?category=...

The database functions are mocked, so these only test what the handler does:
choose the right query for the event, and turn the result into an HTTP response.
"""
from decimal import Decimal
from unittest.mock import patch

import pytest

from event_factory import assert_error, body_of, list_products_event
from query_products import handler


@pytest.fixture
def mock_get_all():
    """Replaces get_all_products (the unfiltered query) for the duration of a test."""
    with patch('query_products.get_all_products') as mock:
        yield mock


@pytest.fixture
def mock_get_by_category():
    """Replaces get_products_by_category for the duration of a test."""
    with patch('query_products.get_products_by_category') as mock:
        yield mock


# An empty filter (?category=) means the same as no filter
@pytest.mark.parametrize('category', [None, ''])
def test_no_category_lists_all_products(mock_get_all, mock_get_by_category, category):
    """Without a category, every product is returned."""
    mock_get_all.return_value = [{'id': 'prod_1', 'price': Decimal('9.99')}, {'id': 'prod_2'}]

    response = handler(list_products_event(category), None)

    assert response['statusCode'] == 200
    assert body_of(response) == [{'id': 'prod_1', 'price': 9.99}, {'id': 'prod_2'}]
    mock_get_by_category.assert_not_called()


def test_category_filters_products(mock_get_all, mock_get_by_category):
    """With a category, the index is queried instead of reading the whole table."""
    mock_get_by_category.return_value = [{'id': 'prod_1'}]

    response = handler(list_products_event('Audio'), None)

    assert response['statusCode'] == 200
    assert body_of(response) == [{'id': 'prod_1'}]
    mock_get_by_category.assert_called_once_with('Audio')
    mock_get_all.assert_not_called()


def test_no_matches_returns_empty_list(mock_get_by_category):
    """Finding nothing is a 200 with an empty list, not a 404."""
    mock_get_by_category.return_value = []

    response = handler(list_products_event('Home'), None)

    assert response['statusCode'] == 200
    assert body_of(response) == []


def test_database_failure_returns_500(mock_get_all):
    """An unexpected error becomes a 500 response instead of crashing the Lambda."""
    mock_get_all.side_effect = RuntimeError('database down')

    assert_error(handler(list_products_event(), None), 500, 'Internal server error')
