"""Initialize the selected Singapore data stack, using an operator identity."""
import argparse
import json
from functools import partial
from pathlib import Path

import boto3
from app.common.data_api import DataAPI

HERE = Path(__file__).resolve().parent
SERVICES = ("Orchestrator", "Planner", "Product", "Profile")


def verify_staging(cluster):
    # StorageEncrypted is false for AWS-owned keys. Older SDKs only return that flag.
    encrypted = (cluster["StorageEncryptionType"] in ("sse-rds", "sse-kms")
                 if "StorageEncryptionType" in cluster else cluster.get("StorageEncrypted") is True)
    if (cluster.get("Status") != "available"
            or cluster.get("VPCNetworkingEnabled") is not True
            or cluster.get("InternetAccessGatewayEnabled") is not False
            or not encrypted):
        raise SystemExit("Staging must be available, encrypted and private before setup")


def create_staging_database(api):
    # Express creates only postgres. CREATE DATABASE must run outside the schema transaction.
    api.target["database"] = "postgres"
    if not api.execute("SELECT datname FROM pg_database WHERE datname = 'mara'"):
        api.execute("CREATE DATABASE mara")
    api.target["database"] = "mara"


def initialize(run, passwords, *, environment):
    # The transaction lock serializes schema checks and seeding across operators.
    run("SELECT pg_advisory_xact_lock(827143)")
    run("CREATE TABLE IF NOT EXISTS mara_migrations (version integer PRIMARY KEY)")
    if not run("SELECT version FROM mara_migrations WHERE version = 1"):
        for service in SERVICES:
            username = "mara_" + service.lower()
            # Never put credentials into SQL text or into a command-line argument.
            run("SELECT set_config('mara.password', :password, true) IS NOT NULL AS configured",
                password=passwords[service])
            run(f"""DO $role$
                BEGIN
                    EXECUTE format('CREATE ROLE %I LOGIN PASSWORD %L',
                                   '{username}', current_setting('mara.password'));
                END
                $role$""")
        for statement in (HERE / "aurora/001.sql").read_text().strip().split(";\n\n"):
            run(statement.removesuffix(";"))
        run("INSERT INTO mara_migrations(version) VALUES (1)")

    if environment != "staging":
        return

    users = (HERE / "data/users.json").read_text()
    run("""INSERT INTO users(user_id, profile)
           SELECT doc->>'_id', doc - '_id' FROM jsonb_array_elements(CAST(:users AS jsonb)) AS doc
           ON CONFLICT (user_id) DO NOTHING""", users=users)
    products = json.loads((HERE / "data/products.json").read_text())
    for start in range(0, len(products), 25):
        run("""INSERT INTO products(name, brand, category, price, description, size_options,
                   attributes, colors, rating, reviews_count, search_text)
               SELECT name, brand, category, price, description, size_options,
                      attributes, colors, rating, reviews_count, search_text
               FROM jsonb_to_recordset(CAST(:products AS jsonb)) AS p(
                   name text, brand text, category text, price numeric, description text,
                   size_options jsonb, attributes jsonb, colors jsonb, rating numeric,
                   reviews_count integer, search_text text)
               ON CONFLICT (name) DO NOTHING""", products=json.dumps(products[start:start + 25]))
    counts = run("SELECT (SELECT count(*) FROM products) AS products, (SELECT count(*) FROM users) AS users")
    if counts != [{"products": len(products), "users": len(json.loads(users))}]:
        raise RuntimeError("Unexpected existing lab data. Review the fixture counts before proceeding.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True, help="Expected AWS account ID")
    parser.add_argument("--environment", choices=("staging", "production"), required=True)
    args = parser.parse_args()
    stack_name = f"mara-{args.environment}-data"
    session = boto3.Session(region_name="ap-southeast-1")
    if session.client("sts").get_caller_identity()["Account"] != args.account:
        raise SystemExit("Wrong AWS account")
    stack = session.client("cloudformation").describe_stacks(StackName=stack_name)["Stacks"][0]
    if stack["StackStatus"] not in ("CREATE_COMPLETE", "UPDATE_COMPLETE"):
        raise SystemExit("Wait for the data stack to finish")
    outputs = {item["OutputKey"]: item["OutputValue"] for item in stack["Outputs"]}
    if outputs["ClusterArn"] != f"arn:aws:rds:ap-southeast-1:{args.account}:cluster:{stack_name}":
        raise SystemExit("Unexpected Aurora cluster")
    if args.environment == "staging":
        cluster = session.client("rds").describe_db_clusters(DBClusterIdentifier=stack_name)["DBClusters"][0]
        verify_staging(cluster)
        if not cluster.get("HttpEndpointEnabled") or not outputs.get("AdminSecretArn"):
            raise SystemExit("Verify networking and update StagingDataAccess to private before setup")
    secrets = session.client("secretsmanager")
    passwords = {}
    for service in SERVICES:
        secret = json.loads(secrets.get_secret_value(SecretId=outputs[service + "SecretArn"])["SecretString"])
        if secret["username"] != "mara_" + service.lower():
            raise SystemExit("Unexpected service username")
        passwords[service] = secret["password"]
    api = DataAPI(outputs["ClusterArn"], outputs["AdminSecretArn"])
    if args.environment == "staging":
        create_staging_database(api)
    api.execute("SELECT 1 AS ready")
    tx = api.client.begin_transaction(**api.target)["transactionId"]
    target = {"resourceArn": outputs["ClusterArn"], "secretArn": outputs["AdminSecretArn"], "transactionId": tx}
    try:
        initialize(partial(api.execute, transaction_id=tx), passwords, environment=args.environment)
    except Exception:
        api.client.rollback_transaction(**target)
        raise
    api.client.commit_transaction(**target)
    for service in SERVICES:
        workload = DataAPI(outputs["ClusterArn"], outputs[service + "SecretArn"])
        if workload.execute("SELECT current_user AS actor") != [{"actor": "mara_" + service.lower()}]:
            raise RuntimeError(f"Check the database login for {service}")
    print(f"{stack_name} schema v1 and service logins verified.")


if __name__ == "__main__":
    main()
