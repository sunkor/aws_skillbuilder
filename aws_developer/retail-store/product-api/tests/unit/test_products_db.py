"""Unit tests for dynamo_db/products_db.py, against a fake DynamoDB table (moto).

The products_table fixture (conftest.py) is a boto3 table that lives in memory.
Most tests follow the same steps: put items directly in the table, call a
products_db function, then check what it returned or what's now in the table.

moto doesn't have outages or permission errors by itself, so the tests for those
replace a single table method with one that raises the error.
"""
from decimal import Decimal
from unittest.mock import patch

import pytest
from botocore.exceptions import ClientError

from dynamo_db import products_db

ARN = 'arn:aws:iam::123456789012:user/creator'
OTHER_ARN = 'arn:aws:iam::123456789012:user/updater'

OLD_TIME = '2020-01-01T00:00:00+00:00'

# Validated fields, as the handlers pass them
FIELDS = {
    'title': 'Gaming Mouse',
    'category': 'Electronics',
    'description': 'Wireless gaming mouse',
    'price': Decimal('79.99'),
}
NEW_FIELDS = {
    'title': 'Headphones',
    'category': 'Audio',
    'description': 'Noise cancelling',
    'price': Decimal('199.99'),
}

ACCESS_DENIED = ClientError(
    {'Error': {'Code': 'AccessDeniedException', 'Message': 'test'}}, 'TestOperation')


def add_product(table, product_id, **overrides):
    """Put a product directly in the table, without using the code being tested."""
    item = {'id': product_id, **FIELDS, 'created_at': OLD_TIME, 'created_by': ARN,
            'updated_at': OLD_TIME, 'updated_by': ARN, **overrides}
    table.put_item(Item=item)
    return item


def saved_product(table, product_id):
    """Read a product directly from the table, or None if it isn't there."""
    return table.get_item(Key={'id': product_id}).get('Item')


def ids(products):
    """The products' ids, sorted because DynamoDB returns them in no useful order."""
    return sorted(product['id'] for product in products)


# --- get_product -----------------------------------------------------------

def test_get_product(products_table):
    """Returns the product with that id, and not another one."""
    expected = add_product(products_table, 'prod_1')
    add_product(products_table, 'prod_2')

    assert products_db.get_product('prod_1') == expected


def test_get_product_unknown_id(products_table):
    """Returns None for an unknown id. The handler relies on this to send a 404."""
    assert products_db.get_product('nonexistent') is None


# --- get_all_products ------------------------------------------------------

def test_get_all_products(products_table):
    """Returns products of every category."""
    add_product(products_table, 'prod_1', category='Audio')
    add_product(products_table, 'prod_2', category='Home')

    assert ids(products_db.get_all_products()) == ['prod_1', 'prod_2']


def test_get_all_products_empty_table(products_table):
    """Returns an empty list, not None, when there are no products."""
    assert products_db.get_all_products() == []


# --- get_products_by_category ----------------------------------------------

def test_get_products_by_category(products_table):
    """Returns only the products in that category, using category-index."""
    add_product(products_table, 'prod_1', category='Audio')
    add_product(products_table, 'prod_2', category='Audio')
    add_product(products_table, 'prod_3', category='Home')

    assert ids(products_db.get_products_by_category('Audio')) == ['prod_1', 'prod_2']


def test_get_products_by_category_no_matches(products_table):
    """Returns an empty list when the category has no products."""
    add_product(products_table, 'prod_1', category='Audio')

    assert products_db.get_products_by_category('Home') == []


# --- Large results ---------------------------------------------------------

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='Known bug: only reads the first page of results')
@pytest.mark.parametrize('list_products', [
    pytest.param(products_db.get_all_products, id='all'),
    pytest.param(lambda: products_db.get_products_by_category('Electronics'), id='by category'),
])
def test_reads_every_page(products_table, list_products):
    """DynamoDB returns at most 1 MB at a time, and the code must ask for the rest."""
    for n in range(5):  # 5 x 300 KB = 1.5 MB, so two pages
        add_product(products_table, f'prod_{n}', description='x' * 300_000)

    assert len(list_products()) == 5


# --- insert_product --------------------------------------------------------

def test_insert_product(products_table):
    """The product is saved, and the returned item is the same as the saved one."""
    returned = products_db.insert_product({'id': 'prod_1', **FIELDS}, ARN)

    saved = saved_product(products_table, 'prod_1')
    assert saved == returned
    assert saved.items() >= FIELDS.items()  # >= means "contains all of"


def test_insert_product_sets_audit_fields(products_table):
    """A new product records who created it and when. It counts as its first update."""
    products_db.insert_product({'id': 'prod_1', **FIELDS}, ARN)

    saved = saved_product(products_table, 'prod_1')
    assert saved['created_by'] == saved['updated_by'] == ARN
    assert saved['created_at'] == saved['updated_at'] > OLD_TIME


def test_insert_product_duplicate_id(products_table):
    """Inserting an id that's taken fails, and leaves the existing product alone."""
    existing = add_product(products_table, 'prod_1')

    with pytest.raises(ValueError, match='prod_1 already exists'):
        products_db.insert_product({'id': 'prod_1', **NEW_FIELDS}, OTHER_ARN)

    assert saved_product(products_table, 'prod_1') == existing


# --- update_product --------------------------------------------------------

def test_update_product(products_table):
    """All four fields change, and the returned item is the same as the saved one."""
    add_product(products_table, 'prod_1')

    returned = products_db.update_product('prod_1', NEW_FIELDS, OTHER_ARN)

    saved = saved_product(products_table, 'prod_1')
    assert saved == returned
    assert saved.items() >= NEW_FIELDS.items()


def test_update_product_audit_fields(products_table):
    """updated_* change, while created_* keep recording the original creation."""
    add_product(products_table, 'prod_1')

    products_db.update_product('prod_1', NEW_FIELDS, OTHER_ARN)

    saved = saved_product(products_table, 'prod_1')
    assert saved['updated_by'] == OTHER_ARN
    assert saved['updated_at'] > OLD_TIME
    assert saved['created_by'] == ARN
    assert saved['created_at'] == OLD_TIME


def test_update_product_leaves_others_alone(products_table):
    """Updating one product doesn't change another."""
    add_product(products_table, 'prod_1')
    other = add_product(products_table, 'prod_2')

    products_db.update_product('prod_1', NEW_FIELDS, OTHER_ARN)

    assert saved_product(products_table, 'prod_2') == other


def test_update_product_unknown_id(products_table):
    """Updating an unknown id fails. By default, DynamoDB would create the item."""
    with pytest.raises(ValueError, match='nonexistent does not exist'):
        products_db.update_product('nonexistent', NEW_FIELDS, ARN)

    assert saved_product(products_table, 'nonexistent') is None


# --- update_product_with_version -------------------------------------------
# Optimistic locking: an update says which version it's based on, and fails if
# someone else has changed the product since. No handler uses this yet.

def test_update_with_current_version(products_table):
    """An update based on the current version succeeds, and increases the version."""
    add_product(products_table, 'prod_1', version=3)

    returned = products_db.update_product_with_version('prod_1', NEW_FIELDS, OTHER_ARN, 3)

    saved = saved_product(products_table, 'prod_1')
    assert saved == returned
    assert saved.items() >= NEW_FIELDS.items()
    assert saved['version'] == 4


def test_update_with_old_version(products_table):
    """An update based on an old version fails, so it can't undo someone's changes."""
    existing = add_product(products_table, 'prod_1', version=4)

    with pytest.raises(ValueError, match='modified by another user'):
        products_db.update_product_with_version('prod_1', NEW_FIELDS, OTHER_ARN, 3)

    assert saved_product(products_table, 'prod_1') == existing


# --- Unexpected DynamoDB errors --------------------------------------------

@pytest.mark.parametrize('table_method, call', [
    pytest.param('put_item',
                 lambda: products_db.insert_product({'id': 'prod_1', **FIELDS}, ARN),
                 id='insert'),
    pytest.param('update_item',
                 lambda: products_db.update_product('prod_1', FIELDS, ARN),
                 id='update'),
    pytest.param('update_item',
                 lambda: products_db.update_product_with_version('prod_1', FIELDS, ARN, 3),
                 id='update with version'),
])
def test_other_errors_are_not_hidden(products_table, table_method, call):
    """Only a failed condition becomes a ValueError. Anything else is a real problem,
    and must not be reported to the client as "already exists" or "does not exist"."""
    with patch.object(products_table, table_method, side_effect=ACCESS_DENIED):
        with pytest.raises(ClientError, match='AccessDeniedException'):
            call()
