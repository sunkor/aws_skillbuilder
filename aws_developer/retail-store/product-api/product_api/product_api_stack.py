"""Defines the AWS resources for the product API.

A request flows: client -> API Gateway -> Lambda function -> DynamoDB table

Running this file's code doesn't create anything in AWS. `cdk synth` turns it
into a CloudFormation template, and `cdk deploy` has CloudFormation build it.
app.py is what creates an instance of the ProductApiStack class below.
"""

# --- Imports ---------------------------------------------------------------

# aws_cdk is the main CDK library. Each aws_* module covers one AWS service.
from aws_cdk import (
    CfnOutput,               # prints a value (here, the API URL) after a deploy
    RemovalPolicy,           # what happens to a resource when its stack is destroyed
    Stack,                   # base class: a group of resources deployed as one unit
    aws_lambda,              # Lambda: runs your Python code on demand
    aws_dynamodb,            # DynamoDB: the NoSQL database
    aws_apigateway as apigw, # API Gateway: the public HTTP endpoint
)

# Base class of everything in CDK. Unused here: it's normally a type hint for
# the scope parameter (scope: Construct).
from constructs import Construct

# Our own helper (pip_layer.py): downloads Python packages built for Linux
from product_api.pip_layer import build_pip_layer


# --- Stack -----------------------------------------------------------------

# Inheriting from Stack makes this class a CloudFormation stack.
class ProductApiStack(Stack):
    # scope:        the parent this stack belongs to (the CDK app in app.py)
    # construct_id: this stack's name, "ProductApiStack"
    # **kwargs:     any other stack options, such as the account and region
    def __init__(self, scope, construct_id, **kwargs):
        super().__init__(scope, construct_id, **kwargs)  # let Stack do its own setup

        # Every resource below starts with the same two arguments:
        #   self        - put the resource in this stack
        #   "SomeName"  - its ID, unique in the stack. Changing an ID makes
        #                 CloudFormation replace the resource with a new one.

        # --- Database ------------------------------------------------------

        # DynamoDB table for the product catalog
        products_table = aws_dynamodb.Table(self, "ProductsTable",
            # Must match the name in lambda_code/dynamo_db/products_db.py
            table_name="Products",
            # Primary key: each product is stored and looked up by a unique id.
            # Other fields (title, price...) don't need to be declared.
            partition_key=aws_dynamodb.Attribute(name="id", type=aws_dynamodb.AttributeType.STRING),
            # Pay for each read and write instead of reserving capacity
            billing_mode=aws_dynamodb.BillingMode.PAY_PER_REQUEST,
            # `cdk destroy` deletes the table and its data (the default keeps it).
            # Fine for a learning stack, but not for production.
            removal_policy=RemovalPolicy.DESTROY,
        )

        # Secondary index for the category queries in products_db.py.
        # It's a second way to look up items: without it, finding products by
        # category would mean reading the whole table.
        products_table.add_global_secondary_index(
            index_name="category-index",
            partition_key=aws_dynamodb.Attribute(name="category", type=aws_dynamodb.AttributeType.STRING)
        )

        # --- Lambda functions ----------------------------------------------

        # Settings shared by the functions below
        lambda_runtime = aws_lambda.Runtime.PYTHON_3_13  # Python version they run on
        code_location = "lambda_code"  # Directory containing Lambda handler files

        # Layer with pydantic, which the Lambda runtime doesn't include.
        # A layer is a bundle of extra packages that functions can share.
        pydantic_layer = aws_lambda.LayerVersion(self, "PydanticLayer",
            compatible_runtimes=[lambda_runtime],
            # pydantic includes compiled code, so it must match the CPU type
            compatible_architectures=[aws_lambda.Architecture.X86_64],
            # from_asset uploads a local folder to AWS during the deploy
            code=aws_lambda.Code.from_asset(
                build_pip_layer("lambda_layer/requirements.txt", "3.13")
            )
        )

        # Get one product: GET /products/{id}
        self.get_product = aws_lambda.Function(self, "GetProduct",
            runtime=lambda_runtime,
            # "file.function": run handler() in lambda_code/get_product.py
            handler="get_product.handler",
            # Every function uploads the whole folder; handler picks the file
            code=aws_lambda.Code.from_asset(code_location)
        )
        # Functions have no database access by default. This adds an IAM
        # permission to read the table (and its index), but not change it.
        products_table.grant_read_data(self.get_product)

        # Create a product: POST /products
        self.insert_product = aws_lambda.Function(self, "InsertProduct",
            runtime=lambda_runtime,
            handler="insert_product.handler",
            layers=[pydantic_layer],  # needs pydantic to validate the input
            code=aws_lambda.Code.from_asset(code_location)
        )
        # This one saves data, so it needs write access too
        products_table.grant_read_write_data(self.insert_product)

        # Update a product: PUT /products/{id}
        self.update_product = aws_lambda.Function(self, "UpdateProduct",
            runtime=lambda_runtime,
            handler="update_product.handler",
            layers=[pydantic_layer],
            code=aws_lambda.Code.from_asset(code_location)
        )
        products_table.grant_read_write_data(self.update_product)

        # List products: GET /products, or GET /products?category=Electronics
        self.query_products = aws_lambda.Function(self, "QueryProducts",
            runtime=lambda_runtime,
            handler="query_products.handler",
            code=aws_lambda.Code.from_asset(code_location)
        )
        products_table.grant_read_data(self.query_products)

        # Answer browsers' CORS checks: before some cross-site requests, a browser
        # sends OPTIONS to ask if they're allowed. Doesn't need the database.
        self.options = aws_lambda.Function(
            self, "Options",
            runtime=aws_lambda.Runtime.PYTHON_3_13,
            handler="options.handler",
            code=aws_lambda.Code.from_asset("lambda_code")
        )

        # --- API Gateway ---------------------------------------------------

        # Create the public API. The stage is one deployed version of it, and its
        # name appears in the URL: https://.../dev/products
        # Note: no authentication is set up, so anyone with the URL can call it.
        api = apigw.RestApi(
            self, "ProductsAPI",
            deploy_options=apigw.StageOptions(stage_name="dev")
        )

        # A resource is a URL path. A method is an HTTP verb on that path.
        # LambdaIntegration passes the request to a function and returns its reply.

        # Path: /products
        products = api.root.add_resource("products")

        products.add_method("GET", apigw.LambdaIntegration(self.query_products))
        products.add_method("POST", apigw.LambdaIntegration(self.insert_product))
        products.add_method("OPTIONS", apigw.LambdaIntegration(self.options))

        # Path: /products/{id}. {id} is a placeholder: for /products/prod_001 the
        # function finds "prod_001" in event["pathParameters"]["id"].
        product_by_id = products.add_resource("{id}")
        product_by_id.add_method("GET", apigw.LambdaIntegration(self.get_product))
        product_by_id.add_method("PUT", apigw.LambdaIntegration(self.update_product))
        product_by_id.add_method("OPTIONS", apigw.LambdaIntegration(self.options))

        # --- Output --------------------------------------------------------

        # Print the API endpoint after deployment
        CfnOutput(self, "ProductsApiUrl", value=api.url)
