import json
import os
import runpy
import shutil
import time
from pathlib import Path
from urllib.parse import unquote_plus

import boto3
import pandas as pd

s3 = boto3.client('s3')
glue = boto3.client('glue')


def handler(event, context):
    locks = boto3.client('dynamodb')
    owner = context.aws_request_id
    locks.put_item(TableName='novacart-lock', Item={'id': {'S': 'publisher'}, 'owner': {'S': owner}, 'expires': {'N': str(int(time.time()) + 360)}}, ConditionExpression='attribute_not_exists(id) OR expires < :now', ExpressionAttributeValues={':now': {'N': str(int(time.time()))}})
    try:
        return process(event, context)
    finally:
        locks.delete_item(TableName='novacart-lock', Key={'id': {'S': 'publisher'}}, ConditionExpression='#owner = :owner', ExpressionAttributeNames={'#owner': 'owner'}, ExpressionAttributeValues={':owner': {'S': owner}})


def process(event, context):
    bucket = os.environ['BUCKET']
    for entry in event['Records']:
        key = unquote_plus(entry['s3']['object']['key'])
        if not key.startswith('raw/') or not key.endswith('/ready.json'):
            continue
        prefix = key.rsplit('/', 1)[0]
        batch = prefix.split('/')[-1]
        manifest = json.loads(s3.get_object(Bucket=bucket, Key=key)['Body'].read())
        if manifest.get('mode') != 'snapshot':
            raise ValueError('Only full snapshots are supported; do not append incremental files.')
        marker = f'reports/{batch}/success.json'
        existing = s3.list_objects_v2(Bucket=bucket, Prefix=marker)
        if existing.get('KeyCount', 0):
            continue
        root = Path('/tmp/novacart')
        shutil.rmtree(root, ignore_errors=True)
        (root / 'src').mkdir(parents=True)
        (root / 'data/raw').mkdir(parents=True)
        try:
            for name in ['orders', 'feedback']:
                s3.download_file(bucket, f'{prefix}/{name}.csv', str(root / f'data/raw/{name}.csv'))
            for script in ['clean_data.py', 'validate_data.py']:
                shutil.copyfile(Path(__file__).parent / script, root / 'src' / script)
                runpy.run_path(str(root / 'src' / script), run_name='__main__')
            frames = {}
            for name in ['orders', 'feedback']:
                frames[name] = pd.read_csv(root / f'data/clean/{name}_clean.csv', dtype='string')
            frames['customers'] = frames['orders'][['customer_id', 'signup_date', 'customer_region']].drop_duplicates()
            if frames['customers']['customer_id'].duplicated().any():
                raise ValueError('Conflicting customer attributes')
            for name, frame in frames.items():
                frame.to_parquet(root / f'{name}.parquet', index=False)
                s3.upload_file(str(root / f'{name}.parquet'), bucket, f'curated/{batch}/{name}/data.parquet')
            for path in (root / 'reports').glob('*.csv'):
                s3.upload_file(str(path), bucket, f'reports/{batch}/{path.name}')
            for name, frame in frames.items():
                table = {'Name': name, 'TableType': 'EXTERNAL_TABLE', 'Parameters': {'classification': 'parquet'}, 'StorageDescriptor': {'Columns': [{'Name': column, 'Type': 'string'} for column in frame.columns], 'Location': f's3://{bucket}/curated/{batch}/{name}/', 'InputFormat': 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat', 'OutputFormat': 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat', 'SerdeInfo': {'SerializationLibrary': 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'}}}
                try:
                    glue.get_table(DatabaseName='novacart', Name=name)
                    glue.update_table(DatabaseName='novacart', TableInput=table)
                except glue.exceptions.EntityNotFoundException:
                    glue.create_table(DatabaseName='novacart', TableInput=table)
            result = {'batch': batch, 'rows': {name: len(frame) for name, frame in frames.items()}, 'observation_date': manifest.get('observation_date'), 'status': 'published'}
            s3.put_object(Bucket=bucket, Key=marker, Body=json.dumps(result).encode())
        except BaseException as error:
            s3.put_object(Bucket=bucket, Key=f'reports/{batch}/failure.json', Body=json.dumps({'error': str(error)}).encode())
            boto3.client('sns').publish(TopicArn=os.environ['TOPIC'], Subject='NovaCart batch failed', Message=f'{batch}: {error}')
            raise
    return {'status': 'complete'}
