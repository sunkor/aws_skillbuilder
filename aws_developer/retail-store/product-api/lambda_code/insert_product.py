import json
import uuid
from decimal import Decimal
import dynamo_db.products_db
from dynamo_db.response_utils import create_success_response, create_error_response
from product_schema import ProductInput
from pydantic import ValidationError

def handler(event, context):
    body = event.get('body') or ''
    try:
        # Parse JSON body (DynamoDB needs Decimal, not float)
        raw_data = json.loads(body, parse_float=Decimal)
        if not isinstance(raw_data, dict):
            return create_error_response(400, 'Request body must be a JSON object')
        
        # Prevent clients from specifying their own ID
        if 'id' in raw_data:
            return create_error_response(400, 'Product id is not allowed')
        
        # Validate input using Pydantic
        item = ProductInput(**raw_data).model_dump()
        
        # Generate unique ID
        product_id = str(uuid.uuid4())
        item['id'] = product_id
        
        # Extract user Amazon Resource Name (ARN) from request context
        user_arn = event.get('requestContext', {}).get('identity', {}).get('userArn', 'unknown')
        
        # Store in DynamoDB
        inserted = dynamo_db.products_db.insert_product(item, user_arn)
        
        # Return created product
        return create_success_response(201, inserted)
    except json.JSONDecodeError:
        return create_error_response(400, 'Request body must be valid JSON')
    except ValidationError as e:
        error_messages = [f"{err['loc'][0]}: {err['msg']}" for err in e.errors()]
        return create_error_response(400, f'Validation failed: {", ".join(error_messages)}')
    except ValueError as e:
        return create_error_response(409, str(e))
    except Exception as e:
        print(f"Unexpected error: {str(e)}")
        return create_error_response(500, f'Internal server error - {str(e)}')