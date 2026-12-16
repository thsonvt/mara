# MARA on this Mac

On a new checkout, copy `local.env.example` to `local.env` and `.env.example` to `.env` only if those files are absent. Supply the gateway credentials locally. The role keys must exist in the corresponding LiteLLM database. This repository excludes the original secrets, Docker volume data, model weights and macOS launch agent. The instructions below assume those prerequisites are already provisioned.

Open [Retail Advisor](http://127.0.0.1:3100/chat). The frontend proxies requests to the private orchestrator. Docker Desktop and the local llama.cpp server on port 18383 must be running. The server uses an independent copy of Qwen3 4B Instruct 2507 Q4_K_M in `~/Library/Application Support/MARA`. The original Ollama service is no longer required.

Start the model on demand after signing in to macOS. If it is already loaded, skip bootstrap. The model takes several seconds to warm up.

```sh
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/Application Support/MARA/local.mara.qwen.plist"
curl -fsS http://127.0.0.1:18383/health
```

To release model memory after stopping the containers, run `launchctl bootout "gui/$(id -u)/local.mara.qwen"`. The server listens only on loopback. As with the previous local runtime, the upstream API key is a placeholder, so keep this port private.

From this directory, start or stop the existing containers with one of these commands. Stopping preserves MongoDB data and PostgreSQL gateway history.

```sh
docker compose -f docker-compose.yml -f compose.local.yaml start
docker compose -f docker-compose.yml -f compose.local.yaml stop
```

On this configured Mac, after editing source, build the shared backend once, then start and seed the dedicated database.

```sh
docker compose -f docker-compose.yml -f compose.local.yaml build orchestrator frontend
docker compose -f docker-compose.yml -f compose.local.yaml up -d --no-build
docker compose -f docker-compose.yml -f compose.local.yaml exec -T orchestrator python helpers/seed.py
```

Wait for all three agents in the Agents view and allow the search index to finish. Select Alice and ask for a waterproof rain jacket in size M under $160. Inspect Trace for the product search and compare its results with the reply. Use sample data only. Local chat history and preferences persist across restarts.

This configuration uses Qwen through llama.cpp and MongoDB Atlas Local text search. The architectural explanations in the upstream demo describe the hosted configuration with Voyage embeddings and reranking. Those services are disabled here. Keep the local configuration free of credentials.

Check the seed counts and a filtered product lookup without calling the model.

```sh
docker compose -f docker-compose.yml -f compose.local.yaml exec -T orchestrator python -m helpers.check_local
```

## Inspect MongoDB on this Mac

[Open the editable component diagram](https://app.excalidraw.com/s/8fAwH215Qqk/3e2jClsIGbG) · [View the PNG](./docs/mara-local-components.png)

On the Mac, paste this URI into MongoDB Compass or another MongoDB client. Select **None** for authentication.

```text
mongodb://127.0.0.1:27017/mara?directConnection=true
```

The local Compose override binds only to IPv4 loopback. Any local process can read or change this demo data. Keep the loopback address in the port mapping. The Python services inside Docker continue to use `mongodb://mongo:27017/?directConnection=true` and select database `mara`.

From Mac Terminal, open the shell already installed in the running MongoDB container.

```sh
docker exec -it mara-mongo-1 mongosh mara
```

Inside mongosh, list collections and inspect Alice’s 16 December trace.

```js
show collections
```

```js
db.tool_invocations.find({session_id: /^d36ca4d2/}, {_id: 0, agent_name: 1, tool_name: 1, latency_ms: 1}).sort({timestamp: 1})
```

For comparison, apply all three constraints directly to the catalog. This returns six jackets in the current seed data. The [observed agent query](./docs/ARCHITECTURE.md#4-trace-one-shopping-request) used text ranking and a five-result limit.

```js
db.products.find({category: "rain_jackets", size_options: "M", "attributes.waterproof": true, price: {$lt: 160}}, {_id: 0, name: 1, price: 1}).sort({price: 1})
```

## Inspect LiteLLM

Open [Gateway Logs](http://127.0.0.1:4000/ui/logs/) as `admin`. From this directory copy the UI password with `sed -n 's/^UI_PASSWORD=//p' .env | pbcopy`. Keep the ignored .env file private. Its salt, database password and virtual keys belong to this local PostgreSQL volume. Do not regenerate them on restart.

The three agents use the ADK LiteLlm adapter to call the private proxy endpoint in local.env. Only the proxy resolves `mara-qwen` to llama.cpp via litellm.yaml. Each agent has a separate model-scoped virtual key. The gateway records prompts, replies and tool messages in PostgreSQL. Use only synthetic records. To stop recording new payloads set `store_prompts_in_spend_logs` to false in litellm.yaml and restart the litellm service. This leaves existing logs intact.

In Logs, inspect a request for the mara-planner, mara-profile or mara-product key. Compare its session ID with MARA's /api/trace/{session_id}. The proxy measures model requests. MARA's Trace tab measures the local tools. The two counts differ because a tool result can trigger another model request.

For a read-only summary without message bodies, run:

```sh
docker compose -f docker-compose.yml -f compose.local.yaml exec -T gateway-db psql -U litellm < helpers/gateway_trace.sql
```
