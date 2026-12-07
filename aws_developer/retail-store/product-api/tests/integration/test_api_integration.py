"""Integration tests: the Lambda handlers and database code working together.

    API Gateway event -> handler -> products_db.py -> fake DynamoDB (moto)

Only AWS is fake here. The unit tests check each part's details, so these cover
what only shows up when the parts are joined, such as a product created by one
handler being found by another.

Not covered: the CDK stack itself (routes, permissions, the deployed API).
product_catalog_queries.txt has commands for trying those by hand.
"""
import pytest

import get_product
import insert_product
import query_products
import update_product
from event_factory import (
    USER_ARN,
    assert_error,
    body_of,
    get_product_event,
    insert_product_event,
    list_products_event,
    update_product_event,
)

# Every test here needs the fake table, so request it once for the whole file
pytestmark = pytest.mark.usefixtures('products_table')


def create(product):
    """Create a product through its handler, and return it."""
    response = insert_product.handler(insert_product_event(product), None)
    assert response['statusCode'] == 201, response
    return body_of(response)


def listed_ids(category=None):
    """List products through the handler, and return their ids."""
    response = query_products.handler(list_products_event(category), None)
    assert response['statusCode'] == 200, response
    return {product['id'] for product in body_of(response)}


# --- Success ---------------------------------------------------------------

def test_create_then_get(product_input):
    """A created product can be fetched by its id, with every field unchanged."""
    created = create(product_input)

    response = get_product.handler(get_product_event(created['id']), None)

    assert response['statusCode'] == 200
    assert body_of(response) == created
    assert created.items() >= product_input.items()  # >= means "contains all of"
    assert created['created_by'] == USER_ARN  # taken from the API Gateway event


def test_update_then_get(product_input):
    """An update is saved, and keeps the id and creation details."""
    created = create(product_input)
    changes = {**product_input, 'title': 'Better Mouse', 'price': 99.5}

    response = update_product.handler(
        update_product_event(created['id'], changes, user_arn='other-arn'), None)
    assert response['statusCode'] == 200

    fetched = body_of(get_product.handler(get_product_event(created['id']), None))
    assert fetched == body_of(response)
    assert fetched == {
        **created, **changes, 'updated_by': 'other-arn', 'updated_at': fetched['updated_at']}


def test_list_products(product_input):
    """Created products are listed, with and without a category filter."""
    mouse = create({**product_input, 'category': 'Electronics'})
    speaker = create({**product_input, 'category': 'Audio'})

    assert listed_ids() == {mouse['id'], speaker['id']}
    assert listed_ids('Audio') == {speaker['id']}
    assert listed_ids('Home') == set()


def test_changing_category_moves_product(product_input):
    """A product is listed under its new category, and no longer under the old one."""
    product = create({**product_input, 'category': 'Electronics'})

    response = update_product.handler(
        update_product_event(product['id'], {**product_input, 'category': 'Audio'}), None)

    assert response['statusCode'] == 200
    assert listed_ids('Electronics') == set()
    assert listed_ids('Audio') == {product['id']}


def test_same_product_twice_gets_two_ids(product_input):
    """Posting the same body again creates a second product, not an overwrite."""
    first = create(product_input)
    second = create(product_input)

    assert first['id'] != second['id']
    assert listed_ids() == {first['id'], second['id']}


# --- Errors ----------------------------------------------------------------

def test_get_unknown_id_returns_404():
    """Fetching a product that doesn't exist is a 404."""
    response = get_product.handler(get_product_event('nonexistent'), None)

    assert_error(response, 404, 'Product not found')


def test_update_unknown_id_returns_404(product_input):
    """Updating a product that doesn't exist is a 404, and doesn't create it."""
    response = update_product.handler(update_product_event('nonexistent', product_input), None)

    assert_error(response, 404, 'nonexistent does not exist')
    assert listed_ids() == set()


def test_rejected_insert_saves_nothing(product_input):
    """An invalid product never reaches the table."""
    response = insert_product.handler(insert_product_event({**product_input, 'price': -1}), None)

    assert_error(response, 400, 'price')
    assert listed_ids() == set()


def test_rejected_update_changes_nothing(product_input):
    """An invalid update leaves the saved product as it was."""
    created = create(product_input)

    response = update_product.handler(
        update_product_event(created['id'], {**product_input, 'price': -1}), None)

    assert_error(response, 400, 'price')
    assert body_of(get_product.handler(get_product_event(created['id']), None)) == created
