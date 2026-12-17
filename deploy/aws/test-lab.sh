#!/usr/bin/env bash
# Offline guard checks. Never contact a real cluster, registry or AWS account.
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME="$tmp" PATH="$tmp:$PATH"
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
  *"describe-stacks"*) echo test-stack ;;
  *"ec2 describe-instance-types --instance-types m7i-flex.large"*) echo False ;;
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
ROLE_ERROR=NoSuchEntity expect_block 'Free Tier' up
grep -Fq 'InstanceTypes: [m7i-flex.large]' deploy/aws/lab.yaml
grep -Fq 'ec2:InstanceType: m7i-flex.large' deploy/aws/access.yaml
test -s "$state/stack-id"
test ! -e "$tmp/unsafe"
echo "Role, stack identity, rollback reporting and retry guards passed."
