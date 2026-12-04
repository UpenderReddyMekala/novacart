import json
import subprocess
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUCKET = 'novacart-159480940063-us-east-1'
REGION = 'us-east-1'


def aws(*args, payload=None):
    command = ['aws', *args, '--region', REGION, '--output', 'json']
    if payload is not None:
        command += ['--cli-input-json', json.dumps(payload)]
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout) if result.stdout.strip() else {}


def main():
    aws('s3api', 'create-bucket', '--bucket', BUCKET)
    aws('s3api', 'put-public-access-block', '--bucket', BUCKET, '--public-access-block-configuration', 'BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true')
    aws('s3api', 'put-bucket-versioning', '--bucket', BUCKET, '--versioning-configuration', 'Status=Enabled')
    trust = {'Version': '2012-10-17', 'Statement': [{'Effect': 'Allow', 'Principal': {'Service': 'lambda.amazonaws.com'}, 'Action': 'sts:AssumeRole'}]}
    try:
        role = aws('iam', 'get-role', '--role-name', 'novacart-pipeline-role')['Role']['Arn']
    except RuntimeError:
        role = aws('iam', 'create-role', '--role-name', 'novacart-pipeline-role', '--assume-role-policy-document', json.dumps(trust))['Role']['Arn']
    topic = aws('sns', 'create-topic', '--name', 'novacart-failures')['TopicArn']
    statements = [
        {'Effect': 'Allow', 'Action': ['s3:GetObject', 's3:PutObject'], 'Resource': f'arn:aws:s3:::{BUCKET}/*'},
        {'Effect': 'Allow', 'Action': 's3:ListBucket', 'Resource': f'arn:aws:s3:::{BUCKET}'},
        {'Effect': 'Allow', 'Action': ['glue:GetTable', 'glue:CreateTable', 'glue:UpdateTable'], 'Resource': ['arn:aws:glue:us-east-1:159480940063:catalog', 'arn:aws:glue:us-east-1:159480940063:database/novacart', 'arn:aws:glue:us-east-1:159480940063:table/novacart/*']},
        {'Effect': 'Allow', 'Action': 'sns:Publish', 'Resource': topic},
        {'Effect': 'Allow', 'Action': ['logs:CreateLogGroup', 'logs:CreateLogStream', 'logs:PutLogEvents'], 'Resource': 'arn:aws:logs:us-east-1:159480940063:log-group:/aws/lambda/novacart-batch*'},
    ]
    aws('iam', 'put-role-policy', '--role-name', 'novacart-pipeline-role', '--policy-name', 'novacart-resources', '--policy-document', json.dumps({'Version': '2012-10-17', 'Statement': statements}))
    try:
        aws('glue', 'create-database', '--database-input', json.dumps({'Name': 'novacart'}))
    except RuntimeError as error:
        if 'AlreadyExists' not in str(error):
            raise
    try:
        aws('athena', 'create-work-group', '--name', 'novacart', '--configuration', json.dumps({'ResultConfiguration': {'OutputLocation': f's3://{BUCKET}/athena-results/'}, 'EnforceWorkGroupConfiguration': True, 'BytesScannedCutoffPerQuery': 1000000000}))
    except RuntimeError as error:
        if 'already' not in str(error).lower():
            raise
    layer_zip = Path('/private/tmp/novacart-layer.zip')
    with zipfile.ZipFile(layer_zip, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in Path('/private/tmp/novacart-layer').rglob('*'):
            if path.is_file() and not any(part in ['__pycache__', 'tests', 'test', 'boto3', 'botocore', 's3transfer'] for part in path.parts):
                archive.write(path, path.relative_to('/private/tmp/novacart-layer'))
    aws('s3api', 'put-object', '--bucket', BUCKET, '--key', 'deployment/layer.zip', '--body', str(layer_zip))
    layer = aws('lambda', 'publish-layer-version', '--layer-name', 'novacart-python', '--content', json.dumps({'S3Bucket': BUCKET, 'S3Key': 'deployment/layer.zip'}), '--compatible-runtimes', 'python3.12')['LayerVersionArn']
    code_zip = Path('/private/tmp/novacart-code.zip')
    with zipfile.ZipFile(code_zip, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in ['aws_handler.py', 'clean_data.py', 'validate_data.py']:
            archive.write(ROOT / 'src' / name, name)
    time.sleep(10)
    function = aws('lambda', 'create-function', '--function-name', 'novacart-batch', '--role', role, '--runtime', 'python3.12', '--handler', 'aws_handler.handler', '--zip-file', f'fileb://{code_zip}', '--layers', layer, '--timeout', '300', '--memory-size', '1024', '--environment', json.dumps({'Variables': {'BUCKET': BUCKET, 'TOPIC': topic}}))['FunctionArn']
    aws('lambda', 'wait', 'function-active', '--function-name', 'novacart-batch')
    aws('lambda', 'put-function-concurrency', '--function-name', 'novacart-batch', '--reserved-concurrent-executions', '1')
    aws('lambda', 'add-permission', '--function-name', 'novacart-batch', '--statement-id', 'S3Ready', '--action', 'lambda:InvokeFunction', '--principal', 's3.amazonaws.com', '--source-arn', f'arn:aws:s3:::{BUCKET}', '--source-account', '159480940063')
    aws('s3api', 'put-bucket-notification-configuration', '--bucket', BUCKET, '--notification-configuration', json.dumps({'LambdaFunctionConfigurations': [{'Id': 'ready', 'LambdaFunctionArn': function, 'Events': ['s3:ObjectCreated:*'], 'Filter': {'Key': {'FilterRules': [{'Name': 'prefix', 'Value': 'raw/'}, {'Name': 'suffix', 'Value': '/ready.json'}]}}}]}))
    for name in ['orders', 'feedback']:
        aws('s3api', 'put-object', '--bucket', BUCKET, '--key', f'raw/batch_001/{name}.csv', '--body', str(ROOT / f'data/raw/{name}.csv'))
    manifest = Path('/private/tmp/novacart-ready.json')
    manifest.write_text(json.dumps({'mode': 'snapshot', 'observation_date': None}))
    aws('s3api', 'put-object', '--bucket', BUCKET, '--key', 'raw/batch_001/ready.json', '--body', str(manifest))
    print(json.dumps({'bucket': BUCKET, 'function': function, 'topic': topic, 'database': 'novacart', 'workgroup': 'novacart'}))


if __name__ == '__main__':
    main()
