import json
import unittest
import uuid
from decimal import Decimal
from unittest.mock import patch

from insert_product import handler


class TestInsertProduct(unittest.TestCase):
    def setUp(self):
        self.new_product = {
            'title': 'Gaming Mouse',
            'category': 'Electronics',
            'description': 'Wireless gaming mouse',
            'price': 79.99,
        }

        # Replace the database insert with a mock that returns the item it was given
        patcher = patch('dynamo_db.products_db.insert_product',
                        side_effect=lambda item, user_arn: item)
        self.mock_insert_product = patcher.start()
        self.addCleanup(patcher.stop)

    def test_insert_product_success(self):
        """Test successful product creation."""
        response = handler({'body': json.dumps(self.new_product)}, None)

        self.assertEqual(response['statusCode'], 201)
        body = json.loads(response['body'])
        uuid.UUID(body.pop('id'))  # Raises ValueError if not a valid UUID
        self.assertEqual(body, self.new_product)

    def test_price_is_sent_to_database_as_exact_decimal(self):
        """DynamoDB rejects floats, so the price must be a Decimal."""
        handler({'body': json.dumps(self.new_product)}, None)

        item = self.mock_insert_product.call_args.args[0]
        self.assertIsInstance(item['price'], Decimal)
        self.assertEqual(item['price'], Decimal('79.99'))

    def test_user_arn_is_passed_to_database(self):
        """Test the caller's ARN is passed on for the audit fields."""
        user_arn = 'arn:aws:iam::123456789012:user/test'

        handler({
            'body': json.dumps(self.new_product),
            'requestContext': {'identity': {'userArn': user_arn}},
        }, None)

        self.assertEqual(self.mock_insert_product.call_args.args[1], user_arn)

    def test_unknown_fields_are_not_saved(self):
        """Test fields outside the schema are dropped."""
        handler({'body': json.dumps({**self.new_product, 'is_admin': True})}, None)

        self.assertNotIn('is_admin', self.mock_insert_product.call_args.args[0])
