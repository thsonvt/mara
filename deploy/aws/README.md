# Disposable MARA infrastructure in Singapore

[lab.yaml](lab.yaml) provisions the infrastructure only. The EC2 machines are the EKS workers. The ECS cluster stays idle until a standalone Fargate task starts. Use the [EKS chart](Chart.yaml) and [ECS task](check.yaml) separately.

For Aurora, use the [staging and production guide](../../environment/README.md). It covers the separate data stacks, schema bootstrap and daily compute teardown. The original Atlas instructions below still apply to the Atlas path.

For GitHub Actions, follow the [release procedure](DELIVERY.md) instead of the local image release steps.

## File guide

| File | Purpose |
|---|---|
| [access.yaml](access.yaml) | CloudFormation IAM roles for the `mara-access` stack |
| [lab.yaml](lab.yaml) | CloudFormation network, EKS, EC2 workers, ECS and ECR |
| [check.yaml](check.yaml) | CloudFormation one-off ECS regression check |
| [cloudwatch.yaml](cloudwatch.yaml) | Optional `mara-cloudwatch` stack for EKS pod and replica metrics |
| [Chart.yaml](Chart.yaml), [values.yaml](values.yaml) and [templates/](templates/) | Helm chart, agent and inference scaling limits, and Kubernetes workloads |
| [autoscaler.yaml](autoscaler.yaml) | EC2 worker scaling settings for the separate Cluster Autoscaler chart |
| [queue.test.yaml](queue.test.yaml) | Prometheus queue signal tests |

Run [lab.sh](lab.sh) from the repository root. The chart uses the shared root `litellm.yaml` as input. Keep the CloudFormation files out of `templates/`, which Helm renders as Kubernetes resources.

## One-time access setup

The [preflight policy](MaraLabPreflight.json) only allows inspection. The default CLI user can keep it. A trusted administrator must review and create [access.yaml](access.yaml) separately. This IAM-only stack creates seven persistent roles. It does not create a cluster, launch an instance or modify the user's policies. Use an administrative session with MFA. Keep root credentials and MFA codes out of the terminal history and chat.

1. In the intended account open [CloudFormation in Singapore](https://ap-southeast-1.console.aws.amazon.com/cloudformation/home?region=ap-southeast-1#/stacks/create/template). Choose **Create stack → With new resources → Choose an existing template → Upload a template file**. Select `deploy/aws/access.yaml` only.
2. Name the stack `mara-access`. Leave the optional CloudFormation execution role unset. Review the seven named roles, acknowledge the named IAM resources and submit if approved. Wait for `CREATE_COMPLETE`. The [AWS upload flow](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/cfn-using-console-create-stack-template.html) stores the template in S3.
3. Confirm that the **IAM user admin** has its own MFA device usable with the CLI. A root user MFA device does not satisfy this role's trust condition. Use the IAM user's security credentials page to find its device ARN. No root access keys are needed.
4. Use a fresh local CLI profile name. The following Bash commands use the existing default source credentials and store only profile settings. Replace the example MFA ARN with the device ARN for that IAM user. Enter the temporary MFA code only into the AWS CLI prompt when requested.

```sh
ACCOUNT=$(aws sts get-caller-identity --profile default --query Account --output text)
aws configure set role_arn "arn:aws:iam::${ACCOUNT}:role/MaraLabDeployer" --profile mara-lab
aws configure set source_profile default --profile mara-lab
aws configure set mfa_serial "arn:aws:iam::${ACCOUNT}:mfa/REPLACE_WITH_DEVICE_NAME" --profile mara-lab
aws configure set region ap-southeast-1 --profile mara-lab
aws configure set duration_seconds 3600 --profile mara-lab
export AWS_PROFILE=mara-lab
aws sts get-caller-identity --query Arn --output text
```

Expect `assumed-role/MaraLabDeployer/` in the result. Use the same profile for CloudFormation, EKS, ECR, Helm and teardown. A session lasts at most one hour. Renew before cleanup. The one-hour session does not terminate infrastructure or delete the roles. [AWS CLI role profiles](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-role.html).

**Authority and limits.** The deployment role operates in Singapore on the two named stacks `mara-lab` and `mara-lab-check`. It can create billable resources. It can manage network resources tagged `Project=mara-lab`, including any pre-existing ones with that tag. Reserve the tag and the `mara-lab` name prefix for this sandbox. The worker launch check requires a CloudFormation call chain, the lab tag and `m7i-flex.large`. An ordinary untagged CLI launch should still be denied. The role can pass the six lab service roles and the named Aurora workload roles to their listed services and can create service-linked roles for EKS, its node groups, Auto Scaling and ECS. It cannot create arbitrary IAM roles, edit IAM policies or grant itself permissions. The CloudFormation role setup is separate from Atlas administration.

## Updating an existing access stack

The access stack defines the worker type once in `Mappings.Lab.Worker.InstanceType`. Its IAM launch condition and the `MaraLabWorkerInstanceType` export use that value. The EKS node group imports it. An older access stack can show `UPDATE_COMPLETE` while still missing this export.

1. Wait for a failed `mara-lab` to reach `DELETE_COMPLETE`. CloudFormation prevents changes to exports while another stack imports them.
2. In the Singapore administrator console, select **mara-access → Update stack → Replace existing template** and upload the current [access.yaml](access.yaml). Review the `LaunchLabWorkers` condition, the EKS node group service role lookup and the worker export. Wait for `UPDATE_COMPLETE`.
3. Run `./deploy/aws/lab.sh preflight` from the repository root. This read-only check uses the deployment role to verify the previous run, role lookup, required exports, EC2 Free Tier eligibility, vCPU quota and resource conflicts. It does not launch instances or guarantee available capacity. Check remaining credits in [AWS Billing](https://console.aws.amazon.com/billing/home#/freetier).
4. `lab.sh up` repeats the checks before it prompts for confirmation. Failed creation triggers automatic deletion. Run `lab.sh status` to see the original failure using the saved stack ID. A successful run needs explicit teardown.

## Test inference while preparing managed Atlas

After `up`, run `./deploy/aws/lab.sh inference` once on a fresh lab. This uploads the private images, runs the ECS check and installs the scaling controllers, Prometheus and Qwen. It reserves the release for managed Atlas and creates no application databases or agents. It consumes AWS credits. Inspect `kubectl -n mara get deployment/qwen,hpa,scaledobject` with the lab kubeconfig.

After [configuring Atlas](../README.md#atlas-infinite) and seeding the catalog, run `MONGODB_MODE=atlas ./deploy/aws/lab.sh release` at the same Git revision to upgrade the existing release. Use `./deploy/aws/lab.sh down` for cleanup even if you only installed inference.

## Before creating compute

- Compare the AWS console account and role with the CLI output below. Use a dedicated sandbox with a verified budget alert, an agreed end time and permission to create **and remove** the stack. Budget alerts can lag. There is no automatic shutdown.
- Check two available zones with `m7i-flex.large` capacity and 8 available Standard On-Demand vCPUs in `ap-southeast-1` (6 at startup, 8 for four nodes). Allow extra capacity for maintenance. Verify [EKS standard support](https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html) for 1.35 and compatible add-ons.
- Check the access stack is in place. The EKS cluster grants Kubernetes administrator access to its creator. Create the lab as MaraLabDeployer without a separate CloudFormation execution role.
- Confirm both inference profiles are available to the account, the provider access requirements are met and organizational policies allow [global inference](https://docs.aws.amazon.com/bedrock/latest/userguide/global-cross-region-inference.html). Requests originate in Singapore and may be processed worldwide. Use synthetic data and approved private images only.

Run from the repository root. The following commands inspect identity, supported versions and the template without provisioning resources.

```sh
export AWS_REGION=ap-southeast-1
aws configure list
aws sts get-caller-identity
aws eks describe-cluster-versions --cluster-versions 1.35 --query 'clusterVersions[].[clusterVersion,versionStatus,endOfStandardSupportDate]'
aws eks describe-addon-versions --kubernetes-version 1.35 --query 'addons[?contains(`["vpc-cni","eks-pod-identity-agent","aws-ebs-csi-driver","metrics-server"]`,addonName)].addonName'
aws cloudformation validate-template --template-body file://deploy/aws/lab.yaml
```

For an offline schema check with [cfn-lint](https://github.com/aws-cloudformation/cfn-lint) installed, run `cfn-lint -r ap-southeast-1 -t deploy/aws/lab.yaml`.

## Cost and access

For the in-cluster database configuration, estimate **US$0.50/hour** with three workers or **US$0.63/hour** with four before credits. December 2026 Singapore rates include [standard EKS](https://aws.amazon.com/eks/pricing/) at US$0.10/hour, [Linux On-Demand EC2 and gp3](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/ap-southeast-1/index.csv) at US$0.1197 per worker-hour and US$0.096 per GB-month, and [public IPv4](https://aws.amazon.com/vpc/pricing/) at US$0.005 per worker-hour. Assume a 50 GiB root disk per worker, two 10 GiB data volumes and a 730-hour month. ECR, transfers, logging, Fargate checks, Bedrock and external Atlas usage are extra. [Free Tier eligible](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html) workers still consume credits while idle.

Each worker has 2 vCPUs and 8 GiB. Qwen requests 1 CPU and 5 GiB with a 1.5 CPU and 6 GiB limit. The three agent roles still use separate workers. Check pod placement and latency under load. The fourth worker provides some headroom, and simultaneous scaling to every configured maximum may leave pods pending.

The dedicated VPC uses two public subnets for internet egress without NAT. The workers have public IPv4 addresses, no SSH key and no public inbound security group rules. EKS uses its private endpoint internally and limits the public Kubernetes API to the operator's IPv4 `/32`. Keep application services internal and use localhost port forwarding. The Fargate task requires `assignPublicIp=ENABLED` and the supplied security group with HTTPS egress only. This is a private application with internet access, unsuitable for a private-subnet-only policy.

The node role includes CNI networking rights. IMDSv2 with a hop limit of one restricts ordinary pods. Keep untrusted workloads and host-networked application pods off this cluster. The [VPC CNI add-on](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy-configure.html) takes over the initial plugin and enables Kubernetes NetworkPolicy. The chart supplies the policies and anti-affinity separating agent roles by host. [Metrics Server](https://docs.aws.amazon.com/eks/latest/userguide/community-addons.html) supports replica scaling. Install Cluster Autoscaler below to let pending replicas trigger a fourth worker.

The [EBS CSI driver](https://docs.aws.amazon.com/eks/latest/userguide/ebs-csi.html) and `mara/mara-gateway` have separate Pod Identity roles. Use the chart's encrypted gp3 storage class. LiteLLM needs the [default SDK credential chain](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-minimum-sdk.html) and a compatible SDK. Keep static AWS credentials out of the containers. Only the gateway role grants model invocation, scoped to the two global profiles in [litellm.yaml](../../litellm.yaml).

## Create and verify

Prefer the [lab commands](../README.md#run-the-singapore-lab-when-ready) for a fresh run. The commands below are a manual alternative for inspection and recovery. Avoid mixing manual stack creation with the automated teardown, which requires the saved stack ID.

**The following deployment starts billing.** Use the reserved stack name `mara-lab` in a fresh sandbox and set `OPERATOR_CIDR` to your actual public IPv4 address followed by `/32`. Use the same account, region and shell for teardown.

```sh
export STACK=mara-lab
aws cloudformation deploy --stack-name "$STACK" --template-file deploy/aws/lab.yaml --parameter-overrides OperatorCidr="${OPERATOR_CIDR:?Set the operator IPv4 /32}"
aws cloudformation describe-stacks --stack-name "$STACK" --query 'Stacks[0].Outputs[].[OutputKey,OutputValue]' --output table
```

Use the three repository URI outputs for immutable Linux amd64 images with unique tags. Record each digest for deployment, rollback and cleanup. Use `EcsClusterName`, `SubnetIds` and `TaskSecurityGroupId` for the standalone task. Keep Kubernetes access local to this shell with a fresh kubeconfig.

```sh
export KUBECONFIG="$(mktemp -d)/config"
aws eks update-kubeconfig --name "$STACK" --kubeconfig "$KUBECONFIG"
kubectl get nodes -o wide
kubectl -n kube-system get pods
kubectl top nodes
```

Expect three Ready workers and metrics after the first collection interval. After the chart install check `kubectl -n mara get pods -o wide`, `kubectl -n mara get pvc,hpa` and verify a request through each model. Check the planner, profile and product pods have distinct node names. Template validation alone proves none of these runtime checks.

## Enable automatic EC2 capacity

[EKS requires all three scaling fields at creation](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-properties-eks-nodegroup-scalingconfig.html). After creating the group once, remove the initial desired size with the following stack update. Keep `BootstrapWorkers=no` on subsequent updates so [Cluster Autoscaler](https://docs.aws.amazon.com/eks/latest/best-practices/cas.html) owns capacity. A replacement group requires repeating the bootstrap sequence.

```sh
aws cloudformation deploy --stack-name "$STACK" --template-file deploy/aws/lab.yaml --parameter-overrides BootstrapWorkers=no OperatorCidr="${OPERATOR_CIDR:?Set the operator IPv4 /32}"
GROUP=$(aws cloudformation describe-stacks --stack-name "$STACK" --query 'Stacks[0].Outputs[?OutputKey==`NodegroupName`].OutputValue | [0]' --output text)
ASG=$(aws eks describe-nodegroup --cluster-name "$STACK" --nodegroup-name "$GROUP" --query 'nodegroup.resources.autoScalingGroups[0].name' --output text)
aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names "$ASG" --query 'AutoScalingGroups[0].Tags[].[Key,Value]' --output table
```

Check the managed group's tags before installation. Discovery requires `k8s.io/cluster-autoscaler/enabled=true` and `k8s.io/cluster-autoscaler/<stack-name>=owned`. The dedicated Pod Identity role permits capacity changes and instance termination only for enabled EKS groups matching both `eks:cluster-name` and `eks:nodegroup-name` for these workers. Investigate any missing tags before proceeding. Match the [controller](https://github.com/kubernetes/autoscaler/releases/tag/cluster-autoscaler-1.35.3) minor version to EKS.

```sh
helm upgrade --install mara-autoscaler cluster-autoscaler --repo https://kubernetes.github.io/autoscaler --version 9.59.0 --namespace kube-system -f deploy/aws/autoscaler.yaml --set-string autoDiscovery.clusterName="$STACK" --wait
kubectl -n kube-system logs -l app.kubernetes.io/instance=mara-autoscaler --tail=40
kubectl -n kube-system get configmap cluster-autoscaler-status -o yaml
```

Verify the status lists the expected group with minimum 3 and maximum 4. An agent or inference HPA can request replicas that fit on the existing nodes. Only unschedulable pods that would fit on a fresh worker can trigger scale-out. A fourth CPU worker increases the estimated hourly baseline to US$1.06 before disk and IP costs. During a load test, watch `kubectl -n mara get hpa,pods -w` alongside `kubectl get nodes -w`. Confirm any fourth worker drains after demand drops and pods can move. Volume placement or disruption constraints may prevent scale-in. Additional replicas may stay Pending at the cap.

## Watch agent scaling in CloudWatch

Once `mara-lab` and its EKS Pod Identity agent are active, an administrator can create the separate **mara-cloudwatch** stack in [CloudFormation in Singapore](https://ap-southeast-1.console.aws.amazon.com/cloudformation/home?region=ap-southeast-1#/stacks). Upload [cloudwatch.yaml](cloudwatch.yaml) and review the named IAM role, performance log group and EKS add-on before creating it. Skip this step if the stack already exists. The collector uses a dedicated role. Application log forwarding and Application Signals stay off. [CloudWatch charges](https://aws.amazon.com/cloudwatch/pricing/) can accrue even when the store is idle.

With the lab kubeconfig selected, verify one collector per Linux worker and check the autoscalers.

```sh
aws --profile mara-lab --region ap-southeast-1 eks describe-addon --cluster-name mara-lab --addon-name amazon-cloudwatch-observability --query 'addon.{Status:status,Issues:health.issues}'
kubectl -n amazon-cloudwatch rollout status daemonset/cloudwatch-agent --timeout=2m
kubectl -n mara get hpa
```

Open the [Product agent graph][product-graph] in Singapore. It shows the last 15 minutes in one-minute intervals. The left axis shows how many pods Kubernetes wants (`replicas_desired`) and how many can serve traffic (`replicas_ready`). The lines overlap when these counts match. The right axis shows average CPU usage. Switch to **Data table** for exact values.

For CPU per replica, choose **Metrics → ContainerInsights** and select `pod_cpu_usage_total` with the dimensions `ClusterName=mara-lab`, `Namespace=mara`, `PodName=product-agent-service` and `FullPodName`. Repeat for `planner-agent-service` and `profile-agent-service`. The HPA compares CPU with the pod request, whereas [pod_cpu_utilization](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Container-Insights-metrics-enhanced-EKS.html) uses node capacity.

[product-graph]: <https://ap-southeast-1.console.aws.amazon.com/cloudwatch/home?region=ap-southeast-1#metricsV2:graph=~(metrics~(~(~'ContainerInsights~'replicas_desired~'ClusterName~'mara-lab~'Namespace~'mara~'PodName~'product-agent-service~(label~'Product*20desired~yAxis~'left))~(~'ContainerInsights~'replicas_ready~'ClusterName~'mara-lab~'Namespace~'mara~'PodName~'product-agent-service~(label~'Product*20ready~yAxis~'left))~(~'ContainerInsights~'pod_cpu_usage_total~'ClusterName~'mara-lab~'Namespace~'mara~'PodName~'product-agent-service~(label~'Product*20CPU~yAxis~'right)))~view~'timeSeries~region~'ap-southeast-1~stat~'Average~period~60~start~'-PT15M~end~'P0D~stacked~false~title~'MARA*20product*20agent*20-*20replica*20count*20and*20CPU)>

Collection starts at installation. Earlier traffic is not backfilled. The one-day retention applies to `/aws/containerinsights/mara-lab/performance` events only.

## Remove the lab

**If installed, remove `mara-cloudwatch` before deleting the cluster.** Save any performance events you need first. An administrator can delete this stack in CloudFormation and verify `DELETE_COMPLETE`. This removes the add-on, its Pod Identity association, dedicated role and performance log group. `lab.sh down` does not remove this separate stack.

Check the lab account, template, VPC and project before deleting anything. For a managed Atlas run, export the data you need first. If a separate `mara-lab-atlas` stack holds the interface endpoint, remove that specific endpoint from Atlas and delete its CloudFormation stack before deleting the VPC. Atlas compute, backup and endpoint services have a separate lifecycle. Terminate only the intended disposable cluster and remove its unused endpoint service, then confirm billing in Atlas. `lab.sh down` does not terminate an Atlas cluster.

The script checks ECR against the current release digests and the previous digests in this run's `rollback-<revision>/` directories before removing workloads. It stops on unknown images. Keep the local state directory intact.

1. Record the stack ID, outputs, running task ARNs and PVC volume IDs. Stop lab tasks, wait for them to stop and delete the separate ECS task stack. Remove any lab load balancers while their controllers still run.
2. Run `helm uninstall mara-autoscaler -n kube-system` to stop capacity changes. Export any data you need before uninstalling the release. Run `helm uninstall mara -n mara` if installed under that name. After removing the MARA ScaledObject, uninstall KEDA with `helm uninstall keda -n keda` only if this lab installed it exclusively. Check `kubectl -n mara get pvc` and `kubectl get pv`. Delete only remaining disposable lab claims and verify the associated EBS volumes disappear **while the CSI driver is still running**.
3. The three private ECR repositories have `EmptyOnDelete: false`. For each output URI (backend, frontend and Qwen), inspect the repository name after the first slash. Remove only verified lab digests. A digest deletion removes every tag pointing at that image. For multi-platform images remove the parent index before its unreferenced children. Stop if any unfamiliar images remain. All three repositories must be empty for normal stack deletion.

```sh
aws ecr describe-images --repository-name "${REPO:?Set one lab repository name}" --query 'imageDetails[].[imageDigest,imageTags]'
aws ecr batch-delete-image --repository-name "$REPO" --image-ids imageDigest="${DIGEST:?Set one verified lab digest}"
aws ecr list-images --repository-name "$REPO"
```

4. After checking the target stack ID against your saved value, delete the infrastructure. Confirm the waiter succeeds. Inspect stack events if deletion fails.

```sh
aws cloudformation describe-stacks --stack-name "$STACK" --query 'Stacks[0].StackId'
aws cloudformation delete-stack --stack-name "$STACK"
aws cloudformation wait stack-delete-complete --stack-name "$STACK"
```

5. Check the recorded IDs in Singapore for leftover EC2 instances, EBS volumes, IPs, network interfaces, clusters, repositories and logs. Review costs again after billing data catches up.

6. After both application stacks are gone, the trusted administrator can delete `mara-access` from the CloudFormation console to revoke future sessions and remove the seven lab roles. Check for the uploaded template in S3. Preserve shared AWS service-linked roles. Keep the existing preflight policy separate.
