# MARA release procedure

[CI](../../.github/workflows/ci.yml) runs on pushes and pull requests without AWS credentials. [Delivery](../../.github/workflows/release.yml) is a separate manual workflow. It requires a reviewed merge to `main`, explicit enablement, protected environments, trusted runners and an already prepared EKS lab. This branch alone deploys nothing.

## Before enabling delivery

1. Read the [environment guide](../../environment/README.md). Confirm the AWS account, Singapore region, cost alerts, teardown owner and deadline. Use one environment per session. Provision the intended Aurora data stack and initialize it separately. No pipeline job runs a database migration. Production must already have approved catalog records to pass its read-only check.
2. Restrict GitHub environments `build`, `staging` and `production` to protected `main`. Require production review and prohibit self-approval. Check [plan support](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) for private repositories. Keep delivery disabled if the equivalent controls are unavailable. Protect changes to workflows, deployment scripts and IAM templates. Restrict job execution to the approved workflow on trusted runners. A runner label alone is not an access control.
3. Use isolated, ephemeral Linux x64 release runners. Never give pull requests access to these runners. Use the `mara-build` label with Docker and the [checksum-verified Qwen file](lab.sh) mounted read-only in `MARA_MODEL_DIR`. Use `mara-staging` and `mara-production` for the appropriate private EKS endpoint or the operator’s allowed /32. Install Bash, Git, Python 3.13, jq, AWS CLI v2, Helm 3 and compatible kubectl. Use a fresh runner for each job. Do not mount developer credentials. Hosted CI needs neither these runners nor the model.
4. Verify the [GitHub OIDC provider](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) and audience `sts.amazonaws.com`. Confirm the immutable repository subject using the GitHub API before applying [release-stack.yaml](release-stack.yaml) as a separate persistent stack with named IAM permissions. Its trust names this repository by owner and repository IDs. Build can push to three immutable-tag repositories. Deployment roles inspect images, the lab stack and its exports. Only the matching deployment role receives namespace access. Review repository storage charges and retain rollback images outside the daily stack.
5. Set GitHub variable `MARA_AWS_ACCOUNT_ID` to the verified twelve-digit ID. Set `MARA_DELIVERY_ENABLED=true` only after the safeguards above are in place. The workflow validates the checkout, account, role, environment and release evidence.

## Prepare a session with MFA

Run these steps only for an authorized session. Use the [lab prerequisites](README.md#before-creating-compute) and a clean checkout. The CD path skips local application builds and Fargate. CI and the release builder test the images instead. The manual lab path is still available.

```sh
MARA_ENV=staging ./deploy/aws/lab.sh preflight
MARA_ENV=staging ./deploy/aws/lab.sh up-cd
MARA_ENV=staging ./deploy/aws/lab.sh prepare-cd
```

Preparation installs the controllers, storage class, temporary secrets and a [namespace role](delivery-rbac.yaml). A separate authorized cluster administrator must add the matching [EKS access entry](https://docs.aws.amazon.com/eks/latest/userguide/creating-access-entries.html) on every new cluster. For staging use the release stack’s `StagingRoleArn` with group `mara-staging-delivery`. For production use `ProductionRoleArn` with group `mara-production-delivery`. Use only the matching entry and no cluster-admin policy. The role can deploy pods, manage Helm secrets and execute checks inside its namespace. Treat access to it as privileged.

```sh
aws eks create-access-entry --region ap-southeast-1 --cluster-name mara-lab --principal-arn "${STAGING_ROLE_ARN:?Use StagingRoleArn}" --type STANDARD --kubernetes-groups mara-staging-delivery
```

## Promote or recover

- **Stage.** Dispatch **MARA delivery** on `main` with target `staging` and both optional fields empty. After CI, the build job publishes backend, frontend and Qwen under the full commit SHA and workflow run ID. The staging job installs these digests, checks SQL identities and ready pods, then runs a two-turn synthetic search and a cross-shopper rejection test. Save the successful run URL and `staging-verified/release.json` in Linear. Use a fresh dispatch after a partial publish because tags are immutable.
- **Switch sessions.** Run `MARA_ENV=staging ./deploy/aws/lab.sh down` and verify cleanup. Repeat the preparation steps with production and the matching access entry. The two data stacks remain separate. No CI job starts or tears down EKS.
- **Promote.** Dispatch on `main` with target `production`, the successful staging run number from its URL (the numeric run ID) and the full approved commit. Review the record before approving the production environment. The workflow validates run provenance and the staging artifact, checks out the staged revision and rechecks the three ECR digests. It never rebuilds during promotion. Production probes perform only GET requests against the shopper API. A failed smoke test prevents a verified artifact. Evidence expires after 30 days or earlier if removed.
- **Recover.** Helm uses atomic installation and upgrade. For a failure after Helm succeeds, stop promotion and inspect the failed step. Re-dispatch production using a previous compatible, successful staging run and its SHA. If the evidence expired, stage a new reviewed revision. Verify the data schema first. An application rollback cannot revert database writes. Save both run URLs, versions, symptoms and recovery result in Linear.
- **End the session.** Use `MARA_ENV=production ./deploy/aws/lab.sh down` for production. Confirm the compute stack and temporary volumes are gone, retained repositories still exist and Aurora pauses. Disable delivery when the exercise ends.

The project log is [MARA · AWS migration and release history](https://linear.app/son-lab/document/mara-aws-migration-and-release-history-4747b49fb3d2). Record commit, Singapore time, CI result, deployment target, verified digests and rollback point separately. A green CI run is evidence for the build only.
