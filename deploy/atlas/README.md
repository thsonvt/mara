# Atlas Infinite lab policy

[infinite.json](infinite.json) is an [Atlas create request](https://www.mongodb.com/docs/api/doc/atlas-admin-api-v2/2024-10-23/operation/operation-creategroupcluster) for one primary and one standby in [AWS Singapore](https://www.mongodb.com/docs/atlas/reference/amazon-aws/). Atlas manages both scaling decisions independently of Helm.

- [Compute](https://www.mongodb.com/docs/atlas/cluster-autoscaling-compute-infinite/) starts at M10 and can scale to M20 and back. A new cluster needs at least 24 hours before automatic downscaling is eligible. Use the Atlas activity feed to verify actual tier changes.
- [Storage](https://www.mongodb.com/docs/atlas/infinite/atlas-infinite-storage/?interface=atlas-api) grows automatically. The lab caps uncompressed collections and indexes at 10 GB with `shardSizeLimitGB`. IOPS and throughput still depend on tier. Monitor **Data Size** and alert at 80% because Atlas can block writes near the cap and throttle earlier in preview.

## Check the defaults offline

Run from the repository root with `jq`.

```sh
jq -e '
  .databaseEdition == "INFINITE" and .clusterType == "REPLICASET" and
  (.replicationSpecs | length == 1) and
  (.replicationSpecs[0].regionConfigs | length == 1 and
    (.[0] | .providerName == "AWS" and .regionName == "AP_SOUTHEAST_1" and
      .electableSpecs == {instanceSize:"M10", nodeCount:2} and
      .autoScaling.compute == {enabled:true, scaleDownEnabled:true, minInstanceSize:"M10", maxInstanceSize:"M20"} and
      .autoScaling.storageConfig.shardSizeLimitGB == 10))
' deploy/atlas/infinite.json
```

## Provision separately from EKS

**Existing Infinite cluster** — skip creation. Review current data size and match the bounds under [Edit Configuration](https://www.mongodb.com/docs/atlas/infinite/atlas-infinite-modify-cluster/). Preserve `storageConfig` on any API update that includes `replicationSpecs` or Atlas clears the cap. A dedicated Core cluster cannot change edition in place.

**New lab only** — this [Atlas CLI command](https://www.mongodb.com/docs/atlas/cli/current/command/atlas-api-clusters-createcluster/) incurs charges. Confirm preview access, M20 pricing, billing alerts and teardown ownership first. Use an authenticated CLI profile and set `ATLAS_PROJECT_ID` to the dedicated lab project.

```sh
atlas api clusters createCluster --version 2024-10-23 --groupId "${ATLAS_PROJECT_ID:?}" --file deploy/atlas/infinite.json --watch
```

[Read back](https://www.mongodb.com/docs/atlas/cli/current/command/atlas-api-clusters-getcluster/) the enforced settings. Substitute the actual cluster name for an existing deployment. Confirm `IDLE`, `INFINITE`, Singapore, M10–M20 with downscaling enabled and the intended cap before [connecting MARA](../README.md#atlas-infinite).

```sh
atlas api clusters getCluster --version 2024-08-05 --groupId "${ATLAS_PROJECT_ID:?}" --clusterName mara-lab |
  jq '{stateName, effectiveDatabaseEdition, region: (.effectiveReplicationSpecs[0].regionConfigs[0] | {regionName, electableSpecs, autoScaling})}'
```
