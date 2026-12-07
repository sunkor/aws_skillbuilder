"""Builds the events that API Gateway passes to the Lambda handlers.

The stack uses a REST API with Lambda proxy integration, whose events have a
fixed shape. Details that matter to the handlers:

  * Absent values are None, not missing: pathParameters, queryStringParameters,
    body and, when the caller isn't authenticated, requestContext.identity.userArn
  * body is a string of JSON, not a dict

There is one function per kind of request. Example:

    event = update_product_event('prod_1', {'title': 'New title'})
    response = update_product.handler(event, None)
"""
import json

USER_ARN = 'arn:aws:iam::123456789012:user/test'


def api_gateway_event(method, resource, *, path_parameters=None,
                      query_parameters=None, body=None, user_arn=USER_ARN):
    """Build an event for any route.

    resource: the route as defined in the stack, e.g. '/products/{id}'
    body:     a dict or list is converted to JSON. A string is sent as it is,
              which lets tests send invalid JSON.
    user_arn: the IAM caller. None means not authenticated.
    """
    if body is not None and not isinstance(body, str):
        body = json.dumps(body)

    # Fill in the placeholders: '/products/{id}' -> '/products/prod_1'
    path = resource.format(**(path_parameters or {}))
    multi_query = {k: [v] for k, v in query_parameters.items()} if query_parameters else None

    return {
        'resource': resource,
        'path': path,
        'httpMethod': method,
        'headers': {'Content-Type': 'application/json'},
        'multiValueHeaders': {'Content-Type': ['application/json']},
        'queryStringParameters': query_parameters,
        'multiValueQueryStringParameters': multi_query,
        'pathParameters': path_parameters,
        'stageVariables': None,
        'requestContext': {
            'resourcePath': resource,
            'httpMethod': method,
            'path': f'/dev{path}',
            'stage': 'dev',
            'requestId': 'test-request-id',
            'identity': {'sourceIp': '127.0.0.1', 'userArn': user_arn},
        },
        'body': body,
        'isBase64Encoded': False,
    }


def list_products_event(category=None):
    """GET /products, or GET /products?category=..."""
    query = None if category is None else {'category': category}
    return api_gateway_event('GET', '/products', query_parameters=query)


def get_product_event(product_id):
    """GET /products/{id}"""
    return api_gateway_event('GET', '/products/{id}', path_parameters={'id': product_id})


def insert_product_event(body, **kwargs):
    """POST /products"""
    return api_gateway_event('POST', '/products', body=body, **kwargs)


def update_product_event(product_id, body, **kwargs):
    """PUT /products/{id}"""
    return api_gateway_event('PUT', '/products/{id}',
                             path_parameters={'id': product_id}, body=body, **kwargs)


def options_event():
    """OPTIONS /products"""
    return api_gateway_event('OPTIONS', '/products')


# --- Helpers for checking what a handler returned --------------------------

def body_of(response):
    """Decode the JSON body of a handler's response."""
    return json.loads(response['body'])


def assert_error(response, status_code, *messages):
    """Check a response's status code, and that its error contains each message."""
    assert response['statusCode'] == status_code, response
    error = body_of(response)['error']
    for message in messages:
        assert message in error
