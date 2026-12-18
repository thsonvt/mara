# MARA on AWS Singapore

One disposable EKS lab runs **one environment at a time**. Each environment has a separate persistent CloudFormation stack, private VPC, encrypted Aurora PostgreSQL Serverless v2 cluster, application secrets, IAM roles and Kubernetes namespace. Both use the same lab account and operator role. This is a learning setup. The production configuration still needs release controls, user authentication, operational review and live validation before serving real shoppers.

| Setting | Staging | Production |
|---|---|---|
| Selector | `MARA_ENV=staging` | `MARA_ENV=production` |
| Helm values | [app](staging-app.yaml), [planner](staging-planner.yaml), [product](staging-product.yaml), [profile](staging-profile.yaml) | [app](production-app.yaml), [planner](production-planner.yaml), [product](production-product.yaml), [profile](production-profile.yaml) |
| Namespace | `mara-staging` | `mara-production` |
| Data stack and cluster | `mara-staging-data` | `mara-production-data` |
| Automated backup retention | 1 day for the free-plan lab | 7 days, requires a plan that supports this retention |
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

1. Create `mara-staging-data` with [data-stack.yaml](../deploy/aws/data-stack.yaml), `Environment=staging` and `StagingDataAccess=pending`. Leave `EngineVersion` empty. [Aurora Express](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/CHAP_GettingStartedAurora.AuroraPostgreSQL.ExpressConfig.html) selects its version and creates the writer. It starts with an IAM-authenticated internet gateway and then attempts to move into the three-subnet staging VPC. Wait for the move. A completed stack alone cannot prove privacy.
2. Verify the network with an authorized RDS identity. Require `available`, VPC networking enabled, gateway disabled, encryption enabled and the staging subnet group and security group. Stop if any value is missing or incorrect. Keep the cluster empty. Once verified, review an update with the original template and `StagingDataAccess=private`. It must modify the existing cluster in place to enable Data API and the managed admin secret. Reject any replacement or network change. Wait for the update and recheck networking. The setup helper repeats the check, creates `mara` from the default `postgres` database, applies schema v1 and seeds only staging. It never imports Atlas data.

```sh
aws rds describe-db-clusters --region ap-southeast-1 --db-cluster-identifier mara-staging-data --query 'DBClusters[0].{Status:Status,VPC:VPCNetworkingEnabled,Gateway:InternetAccessGatewayEnabled,Encryption:StorageEncryptionType,SubnetGroup:DBSubnetGroup,SecurityGroups:VpcSecurityGroups,DataAPI:HttpEndpointEnabled,Capacity:ServerlessV2ScalingConfiguration}'
```

Before starting EKS, create or update `mara-access` with [access.yaml](../deploy/aws/access.yaml) and `DataEnvironment=staging` using an authorized provisioning identity. For production only, update the access stack to `DataEnvironment=production` after staging teardown. Full configuration requires an explicit Singapore engine version supporting [Data API](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.Aurora_Fea_Regions_DB-eng.Feature.Data_API.html) and [zero ACUs](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html), plus an eligible account plan.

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

## CI/CD

[GitHub Actions release guide](../deploy/aws/DELIVERY.md) covers build checks, the retained registry, manual staging and production approvals, rollback and shutdown. [Original Kanopy values](kanopy/) remain available to the inherited Drone pipeline. Delivery is disabled until configured.
