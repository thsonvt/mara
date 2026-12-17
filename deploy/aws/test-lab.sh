#!/usr/bin/env bash
# Offline guard checks. Never contact a real cluster, registry or AWS account.
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp" PATH="$tmp:$PATH"
unset MONGODB_MODE
cat > "$tmp/aws" <<'MOCK'
#!/usr/bin/env bash
case "$*" in
  *"get-caller-identity --profile default"*) echo 000000000000 ;;
  *"get-caller-identity"*) echo "arn:aws:sts::000000000000:assumed-role/${TEST_ROLE:-MaraLabDeployer}/test" ;;
  *"iam get-role --role-name AWSServiceRoleForAmazonEKSNodegroup"*)
    echo "An error occurred (${ROLE_ERROR:-AccessDenied})" >&2; exit 254 ;;
  *"describe-stacks --stack-name arn:aws:cloudformation:ap-southeast-1:000000000000:stack/mara-lab/old"*)
    echo "${OLD_STATUS:-DELETE_COMPLETE}" ;;
  *"describe-stack-events --stack-name arn:aws:cloudformation:ap-southeast-1:000000000000:stack/mara-lab/old"*)
    echo '{"StackEvents":[{"LogicalResourceId":"Other","ResourceStatus":"CREATE_FAILED","ResourceStatusReason":"Resource creation cancelled"},{"LogicalResourceId":"Workers","ResourceStatus":"CREATE_FAILED","ResourceStatusReason":"missing iam:GetRole"}]}' ;;
  *"describe-stacks"*"AuroraEnabled"*) echo "${AURORA_ENABLED:-no}" ;;
  *"describe-stacks"*) echo test-stack ;;
  "config current-context") echo arn:aws:eks:ap-southeast-1:000000000000:cluster/mara-lab ;;
  "ecr list-images --repository-name mara-lab/backend "*) echo "$IMAGES" ;;
  "ecr list-images "*) echo '[]' ;;
  "ecr batch-delete-image "*) echo "$*" >> "$HOME/removed"; echo '{"failures":[]}' ;;
  "cloudformation delete-stack --stack-name test-stack"|"cloudformation wait stack-delete-complete --stack-name test-stack") exit 0 ;;
  *"cloudformation list-exports"*"stack/mara-data/"*)
    echo "MaraDataClusterArn arn:aws:rds:ap-southeast-1:000000000000:cluster:mara"
    for role in Orchestrator Planner Profile Product; do
      echo "MaraData${role}RoleArn arn:aws:iam::000000000000:role/mara-$role"
      if [[ $role != "${MISSING_ROLE:-}" ]]; then
        echo "MaraData${role}SecretArn arn:aws:secretsmanager:ap-southeast-1:000000000000:secret:mara-$role"
      fi
    done ;;
  *"cloudformation list-exports"*)
    for role in Cluster Node Gateway Storage Autoscaler Execution; do
      echo "MaraLab${role}RoleArn role"
    done
    if [[ -n ${WORKER:-} ]]; then echo "MaraLabWorkerInstanceType $WORKER"; fi ;;
  *"ec2 describe-instance-types --instance-types m6i.xlarge"*) echo False ;;
  *"ec2 describe-instance-types --instance-types m7i-flex.large"*) echo True ;;
  *"service-quotas get-service-quota"*) echo 8 ;;
  *"ec2 describe-instances"*|*"eks list-clusters"*|*"ec2 describe-vpcs"*|*"ecr describe-repositories"*) echo 0 ;;
  *) echo "Unexpected AWS operation" >> "$HOME/unsafe"; exit 1 ;;
esac
MOCK
chmod +x "$tmp/aws"
for command in docker helm kubectl curl; do ln -s "$tmp/aws" "$tmp/$command"; done
expect_block() {
  local expected=$1
  shift
  if ./deploy/aws/lab.sh "$@" </dev/null > "$tmp/output" 2>&1; then exit 1; fi
  grep -Fq "$expected" "$tmp/output"
  test ! -e "$tmp/unsafe"
}
TEST_ROLE=UnexpectedRole expect_block 'Expected the MFA deployment role' status
expect_block 'Stack ID differs' release
expect_block 'Stack ID differs' down
expect_block 'Usage:' typo
state="$tmp/.aws/mara-lab-000000000000"
mkdir -p "$state"
echo 'arn:aws:cloudformation:ap-southeast-1:000000000000:stack/mara-lab/old' > "$state/stack-id"
./deploy/aws/lab.sh status > "$tmp/output" 2>&1
grep -q 'Workers.*missing iam:GetRole' "$tmp/output"
! grep -q 'Resource creation cancelled' "$tmp/output" || exit 1
OLD_STATUS=CREATE_IN_PROGRESS expect_block 'CREATE_IN_PROGRESS' up
expect_block 'mara-access' up
export ROLE_ERROR=NoSuchEntity
expect_block 'MaraLabWorkerInstanceType' up
WORKER=m6i.xlarge expect_block 'Free Tier' up
WORKER=m7i-flex.large ./deploy/aws/lab.sh preflight > "$tmp/output"
grep -Fq 'm7i-flex.large' "$tmp/output"
MONGODB_MODE=invalid expect_block 'MONGODB_MODE' preflight
MONGODB_MODE=aurora WORKER=m7i-flex.large MISSING_ROLE=Product expect_block 'MaraDataProductSecretArn' up
MONGODB_MODE=aurora WORKER=m7i-flex.large ./deploy/aws/lab.sh preflight > "$tmp/output"
grep -Fq 'aurora' "$tmp/output"
grep -Fq '!ImportValue MaraLabWorkerInstanceType' deploy/aws/lab.yaml
test "$(grep -Fc '!FindInMap [Lab, Worker, InstanceType]' deploy/aws/access.yaml)" = 2
grep -Fq 'InstanceType: m7i-flex.large' deploy/aws/access.yaml
test -s "$state/stack-id"
test ! -e "$tmp/unsafe"
echo test-stack > "$state/stack-id"
MONGODB_MODE=aurora expect_block 'AuroraEnabled' release
AURORA_ENABLED=yes expect_block 'AuroraEnabled' release
AURORA_ENABLED=yes expect_block 'AuroraEnabled' inference
MONGODB_MODE=aurora AURORA_ENABLED=yes expect_block 'directly' inference
echo 'abc:atlas' > "$state/release"
MONGODB_MODE=aurora AURORA_ENABLED=yes expect_block 'mode differs' release
echo 'arn:aws:cloudformation:ap-southeast-1:000000000000:stack/mara-data/persistent' > "$state/check-id"
expect_block 'check stack' down
mv "$state/check-id" "$tmp/invalid-id"
mkdir "$state/rollback-123456789abc"
current="sha256:$(printf '%064d' 1)"
prior="sha256:$(printf '%064d' 2)"
unknown="sha256:$(printf '%064d' 3)"
echo "$current" > "$state/backend.digest"
echo "$prior" > "$state/rollback-123456789abc/backend.digest"
export IMAGES
IMAGES=$(printf '["%s","%s"]' "$current" "$unknown")
if ./deploy/aws/lab.sh down <<<delete-mara-lab > "$tmp/output" 2>&1; then exit 1; fi
grep -Fq 'Unrecognized images' "$tmp/output"
test ! -e "$tmp/removed"
IMAGES=$(printf '["%s","%s","%s"]' "$current" "$prior" "$prior")
./deploy/aws/lab.sh down <<<delete-mara-lab > "$tmp/output" 2>&1
grep -Fq "imageDigest=$current" "$tmp/removed"
grep -Fq "imageDigest=$prior" "$tmp/removed"
test ! -e "$tmp/unsafe"
expect_block 'Stack ID differs' down
echo "Role, Aurora, stack identity, rollback, release image and retry guards passed."
