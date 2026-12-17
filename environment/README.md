# MARA on AWS Singapore

One disposable EKS lab runs **one environment at a time**. Each environment has a separate persistent CloudFormation stack, private VPC, encrypted Aurora PostgreSQL Serverless v2 cluster, application secrets, IAM roles and Kubernetes namespace. Both use the same lab account and operator role. This is a learning setup. The production configuration still needs release controls, user authentication, operational review and live validation before serving real shoppers.

| Setting | Staging | Production |
|---|---|---|
| Selector | `MARA_ENV=staging` | `MARA_ENV=production` |
| Helm values | [app](staging-app.yaml), [planner](staging-planner.yaml), [product](staging-product.yaml), [profile](staging-profile.yaml) | [app](production-app.yaml), [planner](production-planner.yaml), [product](production-product.yaml), [profile](production-profile.yaml) |
| Namespace | `mara-staging` | `mara-production` |
| Data stack and cluster | `mara-staging-data` | `mara-production-data` |
| Bootstrap | Schema, 135 products and 3 synthetic users | Schema only, no fixtures |
| Product replicas | 1–2 | 1–4 |

Each set of four values files configures one Helm release. The chart handles service DNS and ports. Workload identities can execute SQL through the RDS Data API on the selected cluster with the service's own Secrets Manager credential. The operator initializes the schema separately. The [SQL grants](../helpers/aurora/001.sql) restrict writes and isolate ADK events by application. The temporary PostgreSQL database for LiteLLM stays inside EKS.

## Offline checks

Run from the repository root with the [lab prerequisites](../deploy/aws/README.md), a local backend check image, Python dependencies from [backend requirements](../backend/requirements.txt), and PostgreSQL server tools on PATH. Run PostgreSQL as a non-root user. The helper creates a temporary cluster with a private Unix socket and replaces the AWS transport with psql.

```sh
./deploy/aws/lab.sh check
./deploy/aws/test-lab.sh
PYTHONPATH=backend LITELLM_LOCAL_MODEL_COST_MAP=True python -m unittest discover -s backend/tests
PYTHONPATH=backend python helpers/check_aurora.py
```

## First authorized cloud session

These steps are for a future session. They can incur charges. Compare console identity, CLI identity, region, credit coverage, budget notifications, quotas and permissions with the [AWS checklist](../deploy/aws/README.md#before-creating-compute). Review existing lab state and Atlas endpoints first. Build the images locally before starting the clock. Do not run an automatic deployment on branch push.

1. Start with staging. Update `mara-access` from [access.yaml](../deploy/aws/access.yaml) for the new Pod Identity roles. Use a separate provisioning identity to create `mara-staging-data` from [data-stack.yaml](../deploy/aws/data-stack.yaml) with `Environment=staging` and a supported Singapore `EngineVersion` for [Data API](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.Aurora_Fea_Regions_DB-eng.Feature.Data_API.html) and [zero ACUs](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html). Review named IAM resources, the language extensions transform and the deletion protection setting. Use the original template for updates.
2. Under an authorized setup profile, initialize the selected database with the expected account ID. The helper checks the account and stack, applies schema v1 transactionally, checks the four service logins and seeds only staging. It never imports Atlas data.
3. Use the MFA-backed lab profile for preflight, up and release. The script checks the environment against the stack and recorded revision. Use the direct release path for Aurora. Access the private storefront through the local tunnel.

```sh
./deploy/aws/lab.sh build
PYTHONPATH=backend python helpers/setup_aurora.py --account "${EXPECTED_AWS_ACCOUNT:?Set the verified account ID}" --environment staging
MARA_ENV=staging ./deploy/aws/lab.sh preflight
MARA_ENV=staging ./deploy/aws/lab.sh up
MARA_ENV=staging ./deploy/aws/lab.sh release
MARA_ENV=staging ./deploy/aws/lab.sh connect
```

4. Verify a two-turn conversation and its trace. Keep the session ID. End the tunnel and renew MFA if needed. Allow time for teardown before the end of the 2–4 hour session.

```sh
MARA_ENV=staging ./deploy/aws/lab.sh down
```

5. Verify removal of the compute and check stacks, workers, repositories and EBS volumes. Verify the selected data stack is intact and the writer reaches zero ACUs in CloudWatch. Backups, secrets and storage can still cost money. On the next staging run, reopen the saved conversation. Teardown does not retire Atlas or the Aurora data stacks.
6. For a separately approved production rehearsal, use `production` consistently for the environment parameter, CLI flag, selector and stack name. Supply independently approved production data through a separate import process. The current storefront expects sample shopper IDs. A successful production schema check alone cannot prove shopping works.

## CI/CD handoff

[Original Kanopy values](kanopy/) remain available to the inherited Drone pipeline. The AWS path is manual. The existing lab deletes private ECR images on teardown. Before automated promotion, retain immutable images outside the disposable stack, record the frontend/backend/Qwen digests and chart revision, and promote those exact artifacts after staging evidence and production approval. Use distinct deployment identities and require a rollback rehearsal. A Helm rollback cannot undo a database migration.
