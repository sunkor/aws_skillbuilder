import unittest

from product_schema import ProductInput
from pydantic import ValidationError


class TestProductValidation(unittest.TestCase):
    def setUp(self):
        self.valid_product = {
            'title': 'Wireless Headphones',
            'category': 'Electronics',
            'description': 'High-quality wireless headphones',
            'price': 199.99,
        }

    def test_valid_categories(self):
        """Test every supported category is accepted."""
        for category in ['Electronics', 'Audio', 'Computers', 'Accessories', 'Home']:
            with self.subTest(category=category):
                product = ProductInput(**{**self.valid_product, 'category': category})
                self.assertEqual(product.category, category)

    def test_values_at_the_limits_are_valid(self):
        """Test the smallest and largest allowed values are accepted."""
        for field, value in [
            ('title', 'x'),
            ('title', 'x' * 200),
            ('description', 'x'),
            ('description', 'x' * 1000),
            ('price', '0.01'),
            ('price', '99999999.99'),
        ]:
            with self.subTest(field=field, value=value):
                ProductInput(**{**self.valid_product, field: value})

    def test_invalid_values(self):
        """Test each invalid value is rejected, with the error on the right field."""
        for field, value in [
            ('title', ''),
            ('title', 'x' * 201),
            ('title', None),
            ('category', ''),
            ('category', 'NonexistentCategory'),
            ('category', 'electronics'),  # categories are case-sensitive
            ('description', ''),
            ('description', 'x' * 1001),
            ('price', 0),
            ('price', -50),
            ('price', '9.999'),  # too many decimal places
            ('price', '999999999.99'),  # too many digits
            ('price', 'free'),
        ]:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValidationError) as caught:
                    ProductInput(**{**self.valid_product, field: value})
                self.assertEqual([e['loc'] for e in caught.exception.errors()], [(field,)])

    def test_missing_fields(self):
        """Test every field is required."""
        for field in self.valid_product:
            with self.subTest(field=field):
                product = {k: v for k, v in self.valid_product.items() if k != field}
                with self.assertRaises(ValidationError) as caught:
                    ProductInput(**product)
                self.assertEqual([e['loc'] for e in caught.exception.errors()], [(field,)])
