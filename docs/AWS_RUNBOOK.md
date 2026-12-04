# NovaCart AWS batch pipeline

Region: us-east-1. Bucket: novacart-159480940063-us-east-1.
Lambda: novacart-batch. Glue database and Athena workgroup: novacart.
DynamoDB table novacart-lock serializes publication. The AWS account could not
reserve Lambda concurrency; a conditional expiring lock is used instead.
Asynchronous retries are disabled. Inspect failures and resubmit ready.json
manually after resolving problems. Always submit batches in chronological order.

Upload a complete snapshot of orders.csv and feedback.csv to raw/BATCH_ID/.
Upload ready.json LAST with {"mode":"snapshot","observation_date":null}.
Use a unique batch ID and never overwrite a submitted batch. Replace null with
the provider's actual observation date when known. Incremental input is rejected.
Only submit the next batch after the preceding batch finishes.

Check reports/BATCH_ID/success.json or failure.json. Cleaning and validation
reports are in the same prefix. Curated Parquet files are under curated/BATCH_ID/.
Unknown outcomes stay unknown. Date-based outcome maturity is not fully validated
until an agreed observation date and business rule are implemented.

Athena: select workgroup novacart, database novacart; try:
SELECT COUNT(*) FROM orders;
SELECT order_status, COUNT(*) FROM orders GROUP BY order_status;
SELECT SUM(CAST(order_amount AS DECIMAL(12,2))) FROM orders;

Catalog fields currently use string types to preserve original identifiers and
nullable values. Cast dates/numbers in SQL or reporting models. Do not sum order
revenue after joining multiple feedback rows per order without aggregation.

SNS topic novacart-failures is created. An email subscription must be added and
confirmed by its recipient before email delivery works. CloudWatch contains logs.

Redshift is blocked by SubscriptionRequiredException/OptInRequired in this AWS
account. No warehouse is deployed. Enable the service through the AWS console or
AWS Support before warehouse deployment can continue. Do not expose a future
warehouse publicly; agree on BI connectivity and individual permissions first.

Limitations: this is a serialized practice pipeline, not production orchestration.
Catalog table locations update separately, so readers should wait for success.json
before querying a newly published batch. Duplicate completed batch events are
ignored. Failed batches can be retried; raw files are versioned. Reporting tool
connection and automatic dashboard refresh are separate work and not configured.

Costs: S3 storage/requests, Lambda execution, SNS, CloudWatch and Athena queries
can incur charges. Athena workgroup limits each query to 1 GB scanned. No free
usage assumption is made. Remove the S3 trigger before decommissioning resources.

Verification: batch_001 published 13,618 orders, 5,578 feedback rows and 4,376
customers. Athena query f0a92afd-d4f5-4d17-b353-91f2ab88b6b0 succeeded.
retention_summary is an initial monthly/region reporting view, counting orders
and calculating reorder rate among known outcomes, not a customer churn metric.
The deliberately invalid test_invalid batch is retained as failure-test evidence.
deploy_aws.py is a bootstrap record, not an idempotent redeployment command; the
live deployment includes a DynamoDB lock added after its initial execution.
