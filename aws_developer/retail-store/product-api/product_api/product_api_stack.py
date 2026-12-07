from aws_cdk import BundlingOptions, CfnOutput, Stack, aws_lambda, aws_dynamodb, aws_apigateway as apigw

from aws_cdk import (
    # Duration,
    Stack,
    # aws_sqs as sqs,
)
from constructs import Construct

from product_api.pip_layer import PipLayerBundling

class ProductApiStack(Stack):
    def __init__(self, scope, construct_id, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        # DynamoDB table for the product catalog
        products_table = aws_dynamodb.Table(self, "ProductsTable",
            table_name="Products",
            partition_key=aws_dynamodb.Attribute(name="id", type=aws_dynamodb.AttributeType.STRING),
            billing_mode=aws_dynamodb.BillingMode.PAY_PER_REQUEST
        )

        # Secondary index for the category queries in products_db.py
        products_table.add_global_secondary_index(
            index_name="category-index",
            partition_key=aws_dynamodb.Attribute(name="category", type=aws_dynamodb.AttributeType.STRING)
        )

        # Define Lambda configuration
        lambda_runtime = aws_lambda.Runtime.PYTHON_3_13
        code_location = "lambda_code"  # Directory containing Lambda handler files

        # Layer with pydantic, which the Lambda runtime doesn't include
        pydantic_layer = aws_lambda.LayerVersion(self, "PydanticLayer",
            compatible_runtimes=[lambda_runtime],
            compatible_architectures=[aws_lambda.Architecture.X86_64],
            code=aws_lambda.Code.from_asset("lambda_layer",
                bundling=BundlingOptions(
                    image=lambda_runtime.bundling_image,
                    local=PipLayerBundling("lambda_layer/requirements.txt", "3.13")
                )
            )
        )

        # Create Lambda function for product retrieval
        self.get_product = aws_lambda.Function(self, "GetProduct",
            runtime=lambda_runtime,
            handler="get_product.handler",
            code=aws_lambda.Code.from_asset(code_location)
        )
        products_table.grant_read_data(self.get_product)

        # Create Lambda function for product creation
        self.insert_product = aws_lambda.Function(self, "InsertProduct",
            runtime=lambda_runtime,
            handler="insert_product.handler",
            layers=[pydantic_layer],
            code=aws_lambda.Code.from_asset(code_location)
        )
        products_table.grant_read_write_data(self.insert_product)

        # Create Lambda function for product updates
        self.update_product = aws_lambda.Function(self, "UpdateProduct",
            runtime=lambda_runtime,
            handler="update_product.handler",
            layers=[pydantic_layer],
            code=aws_lambda.Code.from_asset(code_location)
        )
        products_table.grant_read_write_data(self.update_product)

        # Create Lambda function for listing products
        self.query_products = aws_lambda.Function(self, "QueryProducts",
            runtime=lambda_runtime,
            handler="query_products.handler",
            code=aws_lambda.Code.from_asset(code_location)
        )
        products_table.grant_read_data(self.query_products)

        self.options = aws_lambda.Function(
            self, "Options",
            runtime=aws_lambda.Runtime.PYTHON_3_13,
            handler="options.handler",
            code=aws_lambda.Code.from_asset("lambda_code")
        )

        # Create API Gateway and wire it to Lambda
        api = apigw.RestApi(
            self, "ProductsAPI",
            deploy_options=apigw.StageOptions(stage_name="dev")
        )

        products = api.root.add_resource("products")
        
        products.add_method("GET", apigw.LambdaIntegration(self.query_products))
        products.add_method("POST", apigw.LambdaIntegration(self.insert_product))
        products.add_method("OPTIONS", apigw.LambdaIntegration(self.options))

        product_by_id = products.add_resource("{id}")
        product_by_id.add_method("GET", apigw.LambdaIntegration(self.get_product))
        product_by_id.add_method("PUT", apigw.LambdaIntegration(self.update_product))
        product_by_id.add_method("OPTIONS", apigw.LambdaIntegration(self.options))

        # Print the API endpoint after deployment
        CfnOutput(self, "ProductsApiUrl", value=api.url)