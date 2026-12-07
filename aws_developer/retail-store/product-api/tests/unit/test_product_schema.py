"""Unit tests for product_schema.py: the validation rules for a product"""
import pytest
from pydantic import ValidationError

from product_schema import ProductInput


def assert_rejected(product, field):
    """Check a product is invalid because of one field, and no other."""
    with pytest.raises(ValidationError) as caught:
        ProductInput(**product)
    assert [error['loc'] for error in caught.value.errors()] == [(field,)]


@pytest.mark.parametrize('category', ['Electronics', 'Audio', 'Computers', 'Accessories', 'Home'])
def test_valid_categories(product_input, category):
    """Every supported category is accepted."""
    assert ProductInput(**{**product_input, 'category': category}).category == category


# id: names each case in the output, instead of printing 1000-character values
@pytest.mark.parametrize('field, value', [
    pytest.param('title', 'x', id='shortest title'),
    pytest.param('title', 'x' * 200, id='longest title'),
    pytest.param('description', 'x', id='shortest description'),
    pytest.param('description', 'x' * 1000, id='longest description'),
    pytest.param('price', '0.01', id='lowest price'),
    pytest.param('price', '99999999.99', id='highest price'),
])
def test_values_at_the_limits_are_valid(product_input, field, value):
    """The smallest and largest allowed values are accepted."""
    ProductInput(**{**product_input, field: value})


@pytest.mark.parametrize('field, value', [
    pytest.param('title', '', id='empty title'),
    pytest.param('title', 'x' * 201, id='title too long'),
    pytest.param('title', None, id='null title'),
    pytest.param('category', '', id='empty category'),
    pytest.param('category', 'Nonexistent', id='unknown category'),
    pytest.param('category', 'electronics', id='category in wrong case'),
    pytest.param('description', '', id='empty description'),
    pytest.param('description', 'x' * 1001, id='description too long'),
    pytest.param('price', 0, id='zero price'),
    pytest.param('price', -50, id='negative price'),
    pytest.param('price', '9.999', id='too many decimal places'),
    pytest.param('price', '999999999.99', id='too many digits'),
    pytest.param('price', 'free', id='price not a number'),
])
def test_invalid_values_are_rejected(product_input, field, value):
    """Each invalid value is rejected, with the error on the right field."""
    assert_rejected({**product_input, field: value}, field)


@pytest.mark.parametrize('field', ['title', 'category', 'description', 'price'])
def test_every_field_is_required(product_input, field):
    """Leaving out any field is an error."""
    del product_input[field]
    assert_rejected(product_input, field)
