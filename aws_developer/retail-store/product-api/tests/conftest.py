"""Shared test setup. pytest loads this file before any test.

How the tests are organised:

    tests/
      conftest.py       Fixtures (this file)
      event_factory.py  Builds the events API Gateway passes to Lambda
      unit/             One source file at a time. A failure points at that file.
        test_<handler>.py     Lambda handlers, with the database functions mocked
        test_products_db.py   Database functions, against a fake DynamoDB
        test_product_schema.py, test_response_utils.py   Plain Python, no AWS
      integration/      Handlers + database code together, against a fake DynamoDB

The fake DynamoDB is moto: an in-memory imitation that boto3 talks to instead of
AWS. Unlike a Mock, it really stores items and evaluates expressions, so a typo
in an UpdateExpression fails a test. No test needs an AWS account.

    pip install -r requirements-dev.txt
    python -m pytest                     # everything
    python -m pytest tests/unit          # unit tests only
    python -m pytest tests/integration   # integration tests only

Tests marked xfail describe known bugs: they are expected to fail for now. They
are strict, so fixing the bug fails the test until you remove the marker.
"""
import os

# Set before the Lambda code is imported: products_db.py creates a boto3 resource
# on import, which needs a region. The credentials are fake so that no mistake
# in a test can reach your real table.
os.environ['AWS_DEFAULT_REGION'] = 'ap-southeast-2'
os.environ['AWS_ACCESS_KEY_ID'] = 'testing'
os.environ['AWS_SECRET_ACCESS_KEY'] = 'testing'
os.environ['AWS_SESSION_TOKEN'] = 'testing'
os.environ.pop('AWS_PROFILE', None)

import boto3  # noqa: E402 (these imports must come after the settings above)
import pytest  # noqa: E402
from moto import mock_aws  # noqa: E402

from dynamo_db import products_db  # noqa: E402


@pytest.fixture(autouse=True)  # autouse: applies to every test without being asked for
def fake_aws():
    """Send all boto3 calls to moto. Each test starts with an empty fake AWS."""
    with mock_aws():
        yield


@pytest.fixture
def products_table(fake_aws, monkeypatch):
    """An empty fake Products table, which products_db.py uses for this test.

    Keep the keys and index the same as in product_api/product_api_stack.py.
    """
    table = boto3.resource('dynamodb').create_table(
        TableName='Products',
        KeySchema=[{'AttributeName': 'id', 'KeyType': 'HASH'}],
        AttributeDefinitions=[
            {'AttributeName': 'id', 'AttributeType': 'S'},
            {'AttributeName': 'category', 'AttributeType': 'S'},
        ],
        GlobalSecondaryIndexes=[{
            'IndexName': 'category-index',
            'KeySchema': [{'AttributeName': 'category', 'KeyType': 'HASH'}],
            'Projection': {'ProjectionType': 'ALL'},
        }],
        BillingMode='PAY_PER_REQUEST',
    )
    monkeypatch.setattr(products_db, 'table', table)
    return table


@pytest.fixture
def product_input():
    """A valid request body. A new dict per test, so tests can change it freely."""
    return {
        'title': 'Gaming Mouse',
        'category': 'Electronics',
        'description': 'Wireless gaming mouse',
        'price': 79.99,
    }
