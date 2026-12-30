.PHONY: up down logs ps runtime server web test test-runtime test-server test-web spike spike-langfuse

up:
	docker compose -f deploy/docker-compose.yml up -d

down:
	docker compose -f deploy/docker-compose.yml down

logs:
	docker compose -f deploy/docker-compose.yml logs -f --tail=100

ps:
	docker compose -f deploy/docker-compose.yml ps

runtime:
	cd langgraph-agent-runtime && .venv/bin/python -m app.main

server:
	cd langgraph-agent-server && .venv/bin/python -m app.main

web:
	cd langgraph-agent-web && npm run dev

test-runtime:
	cd langgraph-agent-runtime && .venv/bin/pytest -q

test-server:
	cd langgraph-agent-server && .venv/bin/pytest -q

test-web:
	cd langgraph-agent-web && npm test

test: test-runtime test-server test-web

spike:
	cd langgraph-agent-runtime && .venv/bin/python spikes/spike_phase0.py

spike-langfuse:
	cd langgraph-agent-runtime && .venv/bin/python spikes/spike_langfuse.py
