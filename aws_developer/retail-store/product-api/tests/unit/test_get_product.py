import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from get_product import handler


class TestGetProduct(unittest.TestCase):
    @patch('dynamo_db.products_db.get_product')
    def test_get_product_success(self, mock_get_product):
        """Test successful product retrieval."""
        mock_get_product.return_value = {
            'id': 'prod_123',
            'title': 'Wireless Headphones',
            'category': 'Audio',
            'description': 'Noise cancelling',
            'price': Decimal('199.99'),  # DynamoDB returns numbers as Decimal
        }

        response = handler({'pathParameters': {'id': 'prod_123'}}, None)

        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(response['headers']['Content-Type'], 'application/json')
        self.assertEqual(response['headers']['Access-Control-Allow-Origin'], '*')
        body = json.loads(response['body'])
        self.assertEqual(body['id'], 'prod_123')
        self.assertEqual(body['title'], 'Wireless Headphones')
        self.assertEqual(body['price'], 199.99)
        mock_get_product.assert_called_once_with('prod_123')
