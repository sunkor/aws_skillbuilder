import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from update_product import handler


class TestUpdateProduct(unittest.TestCase):
    @patch('update_product.update_product')
    def test_update_product_success(self, mock_update_product):
        """Test successful product update."""
        mock_update_product.return_value = {'id': 'prod_123', 'price': Decimal('149.99')}

        response = handler({
            'pathParameters': {'id': 'prod_123'},
            'body': json.dumps({
                'title': 'Wireless Headphones v2',
                'category': 'Audio',
                'description': 'Improved battery',
                'price': 149.99,
            }),
            'requestContext': {'identity': {'userArn': 'test-arn'}},
        }, None)

        self.assertEqual(response['statusCode'], 200)
        self.assertEqual(json.loads(response['body']), {'id': 'prod_123', 'price': 149.99})
        mock_update_product.assert_called_once_with('prod_123', {
            'title': 'Wireless Headphones v2',
            'category': 'Audio',
            'description': 'Improved battery',
            'price': Decimal('149.99'),
        }, 'test-arn')
