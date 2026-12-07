"""pytest loads this file before the tests in this folder."""
import os
import sys
from pathlib import Path

# Let the tests import the Lambda code the way Lambda does (e.g. "import get_product")
LAMBDA_CODE = Path(__file__).resolve().parents[2] / 'lambda_code'
sys.path.insert(0, str(LAMBDA_CODE))

# products_db.py creates a boto3 resource on import, which needs a region.
# The fake credentials make sure a missed mock can't touch your real table.
os.environ['AWS_DEFAULT_REGION'] = 'ap-southeast-2'
os.environ['AWS_ACCESS_KEY_ID'] = 'testing'
os.environ['AWS_SECRET_ACCESS_KEY'] = 'testing'
os.environ['AWS_SESSION_TOKEN'] = 'testing'
os.environ.pop('AWS_PROFILE', None)
