"""Tests for dynamo_db/products_db.py, with the DynamoDB table mocked."""
import unittest
from decimal import Decimal
from unittest.mock import patch

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from dynamo_db import products_db


def client_error(code):
    return ClientError({'Error': {'Code': code, 'Message': 'test'}}, 'TestOperation')


class TestProductsDb(unittest.TestCase):
    def setUp(self):
        patcher = patch('dynamo_db.products_db.table')
        self.table = patcher.start()
        self.addCleanup(patcher.stop)

        self.fields = {
            'title': 'Gaming Mouse',
            'category': 'Electronics',
            'description': 'Wireless gaming mouse',
            'price': Decimal('79.99'),
        }

    # --- get ---

    def test_get_product(self):
        self.table.get_item.return_value = {'Item': {'id': 'prod_123'}}

        self.assertEqual(products_db.get_product('prod_123'), {'id': 'prod_123'})
        self.table.get_item.assert_called_once_with(Key={'id': 'prod_123'})

    def test_get_product_not_found(self):
        self.table.get_item.return_value = {}  # DynamoDB leaves out 'Item'

        self.assertIsNone(products_db.get_product('nonexistent'))

    def test_get_all_products(self):
        self.table.scan.return_value = {'Items': [{'id': 'prod_1'}, {'id': 'prod_2'}]}

        self.assertEqual(products_db.get_all_products(), [{'id': 'prod_1'}, {'id': 'prod_2'}])

    @unittest.expectedFailure  # Known bug: only reads the first page. Remove this line once fixed.
    def test_get_all_products_reads_every_page(self):
        """DynamoDB returns at most 1 MB per scan, plus a key to continue from."""
        self.table.scan.side_effect = [
            {'Items': [{'id': 'prod_1'}], 'LastEvaluatedKey': {'id': 'prod_1'}},
            {'Items': [{'id': 'prod_2'}]},
        ]

        self.assertEqual(products_db.get_all_products(), [{'id': 'prod_1'}, {'id': 'prod_2'}])

    def test_get_products_by_category(self):
        self.table.query.return_value = {'Items': [{'id': 'prod_1'}]}

        self.assertEqual(products_db.get_products_by_category('Audio'), [{'id': 'prod_1'}])
        self.table.query.assert_called_once_with(
            IndexName='category-index',
            KeyConditionExpression=Key('category').eq('Audio'),
        )

    # --- insert ---

    def test_insert_product_adds_audit_fields(self):
        item = products_db.insert_product({'id': 'prod_123', **self.fields}, 'test-arn')

        self.assertEqual(item['created_by'], 'test-arn')
        self.assertEqual(item['updated_by'], 'test-arn')
        self.assertTrue(item['created_at'])
        self.assertEqual(item['created_at'], item['updated_at'])
        self.table.put_item.assert_called_once_with(
            Item=item, ConditionExpression='attribute_not_exists(id)')

    def test_insert_product_duplicate_id(self):
        self.table.put_item.side_effect = client_error('ConditionalCheckFailedException')

        with self.assertRaisesRegex(ValueError, 'prod_123 already exists'):
            products_db.insert_product({'id': 'prod_123', **self.fields}, 'test-arn')

    def test_insert_product_other_errors_are_raised(self):
        self.table.put_item.side_effect = client_error('AccessDeniedException')

        with self.assertRaises(ClientError):
            products_db.insert_product({'id': 'prod_123', **self.fields}, 'test-arn')

    # --- update ---

    def test_update_product(self):
        self.table.update_item.return_value = {'Attributes': {'id': 'prod_123'}}

        self.assertEqual(
            products_db.update_product('prod_123', self.fields, 'test-arn'), {'id': 'prod_123'})

        request = self.table.update_item.call_args.kwargs
        self.assertEqual(request['Key'], {'id': 'prod_123'})
        self.assertEqual(request['ConditionExpression'], 'attribute_exists(id)')
        values = request['ExpressionAttributeValues']
        self.assertEqual(values[':updated_by'], 'test-arn')
        self.assertTrue(values[':updated_at'])
        for field, value in self.fields.items():
            self.assertEqual(values[f':{field}'], value)
            self.assertIn(f'{field} = :{field}', request['UpdateExpression'])

    def test_update_product_not_found(self):
        self.table.update_item.side_effect = client_error('ConditionalCheckFailedException')

        with self.assertRaisesRegex(ValueError, 'nonexistent does not exist'):
            products_db.update_product('nonexistent', self.fields, 'test-arn')

    def test_update_product_other_errors_are_raised(self):
        self.table.update_item.side_effect = client_error('AccessDeniedException')

        with self.assertRaises(ClientError):
            products_db.update_product('prod_123', self.fields, 'test-arn')

    # --- update with version (optimistic locking) ---

    def test_update_product_with_version(self):
        products_db.update_product_with_version('prod_123', self.fields, 'test-arn', 3)

        request = self.table.update_item.call_args.kwargs
        self.assertIn('version = :expected_version', request['ConditionExpression'])
        self.assertEqual(request['ExpressionAttributeValues'][':expected_version'], 3)
        self.assertEqual(request['ExpressionAttributeValues'][':new_version'], 4)

    def test_update_product_with_stale_version(self):
        self.table.update_item.side_effect = client_error('ConditionalCheckFailedException')

        with self.assertRaisesRegex(ValueError, 'modified by another user'):
            products_db.update_product_with_version('prod_123', self.fields, 'test-arn', 3)
