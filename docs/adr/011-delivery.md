# ADR 011 · Build one backend image and configure four runtime roles

**Configured** · Local Compose and upstream Kubernetes manifests · Recorded 16 December 2026 · [Decision index](README.md)

## Context

The API and agents share dependencies and persistence code. The upstream chart deploys one pod template per release.

## Decision

Reuse one Python image definition for four roles. Local Compose starts the Uvicorn entry points separately. The upstream Drone pipeline builds frontend and backend images and defines four Helm releases per environment. App contains Next.js and the FastAPI sidecar. Planner, Profile and Product each have a release. Staging and production builds use different branches and image tags.

## Alternatives

Separate image pipelines reduce release coupling but duplicate build work. A single pod for everything simplifies addressing but makes independent scaling harder.

## Consequences

A common build encourages compatible dependencies. The configured pipeline deploys the roles together in sequence, so an agent-only change can still cause several rollouts. Separate releases permit version skew. This checkout does not establish which cluster revisions are live.

## When to revisit

Split the pipeline when services have demonstrably different release or rollback needs. Check card URLs, protocol compatibility and a full recommendation after a change. The AWS exercise in the sprint remains a plan.

## Evidence

[Dockerfile](../../backend/Dockerfile) · [Entrypoint](../../backend/docker-entrypoint.sh) · [Drone](../../.drone.yml) · [App pod](../../environment/production-app.yaml) · [Deployment walkthrough](../ARCHITECTURE.md#31-what-happens-when-a-change-ships)
