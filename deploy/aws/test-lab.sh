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
  *"describe-stacks"*) echo test-stack ;;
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
echo "Wrong role, missing stack identity and unknown commands blocked."
