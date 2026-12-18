"""Exercise the shell release gates using local fake GitHub and AWS commands."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ACCOUNT = "123456789012"
DIGEST = "sha256:" + "a" * 64


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        self.env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                        TARGET="production", APPROVED_COMMIT=self.sha, STAGING_RUN="123",
                        GITHUB_OUTPUT=str(self.root / "out"), RUNNER_TEMP=str(self.root),
                        MARA_ACCOUNT=ACCOUNT, RELEASE_RUN="123", RELEASE_SHA=self.sha)
        self.fake("gh", """case "$2" in
            */123) echo "$RUN_JSON" ;;
            */123/artifacts) echo "$ARTIFACTS_JSON" ;;
            *) exit 2 ;;
        esac""")
        self.run_data = {"id": 123, "head_sha": self.sha, "head_branch": "main",
                         "path": ".github/workflows/release.yml", "event": "workflow_dispatch",
                         "head_repository": {"full_name": "thsonvt/mara"}, "conclusion": "success"}
        self.env["ARTIFACTS_JSON"] = '{"artifacts":[{"name":"staging-verified","expired":false}]}'

    def fake(self, name, body):
        file = self.root / name
        file.write_text("#!/bin/bash\nset -eu\n" + body + "\n")
        file.chmod(0o700)

    def candidate(self, **overrides):
        self.env["RUN_JSON"] = json.dumps({**self.run_data, **overrides})
        return subprocess.run(["bash", "deploy/aws/candidate.sh"], env=self.env, check=False, capture_output=True)

    def test_verified_candidate(self):
        self.assertEqual(self.candidate().returncode, 0)
        self.assertEqual((self.root / "out").read_text(), f"revision={self.sha}\nrun=123\n")

    def test_invalid_origin_and_failure_block_promotion(self):
        for field, value in (("conclusion", "failure"), ("head_sha", "0" * 40),
                             ("event", "push"), ("path", ".github/workflows/ci.yml"),
                             ("head_branch", "feature"), ("head_repository", {"full_name": "other/repo"})):
            with self.subTest(field=field):
                self.assertNotEqual(self.candidate(**{field: value}).returncode, 0)
        self.assertFalse((self.root / "out").exists())

    def test_expired_or_unverified_artifact_blocks_promotion(self):
        for name, expired in (("candidate", False), ("staging-verified", True)):
            self.env["ARTIFACTS_JSON"] = json.dumps({"artifacts": [{"name": name, "expired": expired}]})
            self.assertNotEqual(self.candidate().returncode, 0)

    def test_manifest_and_registry_mismatch_block_kubernetes(self):
        self.fake("aws", """case "$1 $2" in
            "sts get-caller-identity") echo "arn:aws:sts::${MARA_ACCOUNT}:assumed-role/MaraReleaseProduction/test" ;;
            "cloudformation describe-stacks") echo production ;;
            "cloudformation list-exports")
                stack=mara-production-data
                echo "$stack-ClusterArn arn:aws:rds:ap-southeast-1:$MARA_ACCOUNT:cluster:$stack"
                for role in Orchestrator Planner Profile Product; do
                    echo "$stack-${role}RoleArn arn:aws:iam::$MARA_ACCOUNT:role/MaraData-production-${role}Role"
                    echo "$stack-${role}SecretArn arn:aws:secretsmanager:ap-southeast-1:$MARA_ACCOUNT:secret:$stack-${role}Secret-abc123"
                done ;;
            "ecr describe-images") echo mismatched ;;
            *) touch "$RUNNER_TEMP/unsafe"; exit 2 ;;
        esac""")
        for name in ("helm", "kubectl", "docker"):
            self.fake(name, 'touch "$RUNNER_TEMP/unsafe"; exit 2')
        manifest = self.root / "candidate/release.json"
        manifest.parent.mkdir()
        record = {"run": "123", "account": ACCOUNT, "commit": self.sha,
                  "images": dict.fromkeys(["backend", "frontend", "qwen"], DIGEST)}
        for change, error in (({"run": "88"}, "evidence mismatch"), ({"images": {}}, "evidence mismatch"),
                              ({}, "mismatched backend digest")):
            manifest.write_text(json.dumps({**record, **change}))
            result = subprocess.run(["bash", "deploy/aws/deliver.sh", "production"], env=self.env,
                                    check=False, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertFalse((self.root / "unsafe").exists())
