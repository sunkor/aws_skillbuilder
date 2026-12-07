import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from query_products import handler


@patch('query_products.get_products_by_category')
@patch('query_products.get_all_products')
class TestQueryProducts(unittest.TestCase):
    def test_no_category_returns_all_products(self, mock_get_all, mock_get_by_category):
        """Test all products are listed when there's no category filter."""
        mock_get_all.return_value = [{'id': 'prod_1', 'price': Decimal('9.99')}, {'id': 'prod_2'}]

        # API Gateway sends None when there is no query string
        response = handler({'queryStringParameters': None}, None)

        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(json.loads(response['body']),
                         [{'id': 'prod_1', 'price': 9.99}, {'id': 'prod_2'}])
        mock_get_by_category.assert_not_called()

    def test_category_returns_matching_products(self, mock_get_all, mock_get_by_category):
        """Test products are filtered by category."""
        mock_get_by_category.return_value = [{'id': 'prod_1', 'category': 'Audio'}]

        response = handler({'queryStringParameters': {'category': 'Audio'}}, None)

        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(json.loads(response['body']), [{'id': 'prod_1', 'category': 'Audio'}])
        mock_get_by_category.assert_called_once_with('Audio')
        mock_get_all.assert_not_called()

    def test_no_matches_returns_empty_list(self, mock_get_all, mock_get_by_category):
        """Test no matches is a 200 with an empty list, not a 404."""
        mock_get_by_category.return_value = []

        response = handler({'queryStringParameters': {'category': 'Home'}}, None)

        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(json.loads(response['body']), [])
