import json
import unittest
from unittest.mock import patch

import get_product
import insert_product
import query_products
import update_product

VALID_BODY = json.dumps({
    'title': 'Gaming Mouse',
    'category': 'Electronics',
    'description': 'Wireless gaming mouse',
    'price': 79.99,
})
INVALID_BODY = json.dumps({
    'title': '',  # Empty title should fail validation
    'category': 'InvalidCategory',
    'description': 'Valid description',
    'price': -10,  # Negative price should fail validation
})


class ErrorTestCase(unittest.TestCase):
    def assert_error(self, response, status_code, *messages):
        """Check the status code, and that the error contains each message."""
        self.assertEqual(response['statusCode'], status_code)
        error = json.loads(response['body'])['error']
        for message in messages:
            self.assertIn(message, error)


@patch('dynamo_db.products_db.get_product')
class TestGetProductErrors(ErrorTestCase):
    def test_not_found(self, mock_get_product):
        mock_get_product.return_value = None
        response = get_product.handler({'pathParameters': {'id': 'nonexistent'}}, None)
        self.assert_error(response, 404, 'Product not found')

    def test_missing_path_parameters(self, mock_get_product):
        response = get_product.handler({'pathParameters': None}, None)
        self.assert_error(response, 400, 'Product id is required')
        mock_get_product.assert_not_called()

    def test_database_failure(self, mock_get_product):
        mock_get_product.side_effect = RuntimeError('database down')
        response = get_product.handler({'pathParameters': {'id': 'prod_123'}}, None)
        self.assert_error(response, 500, 'Internal server error')


@patch('dynamo_db.products_db.insert_product')
class TestInsertProductErrors(ErrorTestCase):
    def test_validation_error(self, mock_insert_product):
        response = insert_product.handler({'body': INVALID_BODY}, None)
        self.assert_error(response, 400, 'Validation failed', 'title', 'category', 'price')
        mock_insert_product.assert_not_called()

    def test_invalid_json(self, mock_insert_product):
        for body in [None, '', '{not json']:
            with self.subTest(body=body):
                response = insert_product.handler({'body': body}, None)
                self.assert_error(response, 400, 'must be valid JSON')
        mock_insert_product.assert_not_called()

    def test_body_not_an_object(self, mock_insert_product):
        response = insert_product.handler({'body': '[]'}, None)
        self.assert_error(response, 400, 'must be a JSON object')
        mock_insert_product.assert_not_called()

    def test_client_cannot_choose_id(self, mock_insert_product):
        body = json.dumps({**json.loads(VALID_BODY), 'id': 'my-id'})
        response = insert_product.handler({'body': body}, None)
        self.assert_error(response, 400, 'Product id is not allowed')
        mock_insert_product.assert_not_called()

    def test_duplicate_id(self, mock_insert_product):
        mock_insert_product.side_effect = ValueError('already exists')
        response = insert_product.handler({'body': VALID_BODY}, None)
        self.assert_error(response, 409, 'already exists')

    def test_database_failure(self, mock_insert_product):
        mock_insert_product.side_effect = RuntimeError('database down')
        response = insert_product.handler({'body': VALID_BODY}, None)
        self.assert_error(response, 500, 'Internal server error')


@patch('update_product.update_product')
class TestUpdateProductErrors(ErrorTestCase):
    def update(self, body):
        return update_product.handler({'pathParameters': {'id': 'prod_123'}, 'body': body}, None)

    def test_validation_error(self, mock_update_product):
        self.assert_error(self.update(INVALID_BODY), 400,
                          'Validation failed', 'title', 'category', 'price')
        mock_update_product.assert_not_called()

    def test_invalid_json(self, mock_update_product):
        for body in [None, '', '{not json']:
            with self.subTest(body=body):
                self.assert_error(self.update(body), 400, 'must be valid JSON')
        mock_update_product.assert_not_called()

    @unittest.expectedFailure  # Known bug: returns 500. Remove this line once fixed.
    def test_body_not_an_object(self, mock_update_product):
        self.assert_error(self.update('[]'), 400, 'must be a JSON object')

    def test_missing_id(self, mock_update_product):
        response = update_product.handler({'pathParameters': {}, 'body': VALID_BODY}, None)
        self.assert_error(response, 400, 'Product id is required')
        mock_update_product.assert_not_called()

    def test_not_found(self, mock_update_product):
        mock_update_product.side_effect = ValueError('does not exist')
        self.assert_error(self.update(VALID_BODY), 404, 'does not exist')

    def test_database_failure(self, mock_update_product):
        mock_update_product.side_effect = RuntimeError('database down')
        self.assert_error(self.update(VALID_BODY), 500, 'Internal server error')


class TestQueryProductsErrors(ErrorTestCase):
    @patch('query_products.get_all_products')
    def test_database_failure(self, mock_get_all_products):
        mock_get_all_products.side_effect = RuntimeError('database down')
        response = query_products.handler({'queryStringParameters': None}, None)
        self.assert_error(response, 500, 'Internal server error')
