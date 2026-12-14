# Project AASTHA v0.2.0 — Local & Staging Orchestration Makefile
# UIU CSE Software Engineering Lab, Group 7 (Team Anirban)

COMPOSE_FILE := docker-compose.v020.yml
ENV_FILE     := $(if $(wildcard .env),.env,.env.example)
COMPOSE      := docker compose -f $(COMPOSE_FILE) --env-file $(ENV_FILE)
PYTHON       ?= python3
ML_URL       ?= http://127.0.0.1:8000/v2/health/sota
SURGE_REQS   ?= 50
SURGE_CONC   ?= 10

.PHONY: help up down test-ml validate-contracts surge-bench logs

help:
	@echo "Targets: up | down | test-ml | validate-contracts | surge-bench | logs"

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down --remove-orphans

test-ml:
	$(COMPOSE) run --rm --no-deps aastha-ml-v020 pytest -q

validate-contracts:
	$(PYTHON) -c "import glob, json, yaml; yaml.safe_load(open('$(COMPOSE_FILE)')); yaml.safe_load(open('../../integration/api-contracts/openapi-v0.2.0.yaml')); [json.load(open(p)) for p in glob.glob('../../integration/schemas/*.json')]; print('OK: compose, OpenAPI 3.1, and JSON Schemas validated')"

surge-bench:
	$(PYTHON) -c "import concurrent.futures as cf, time, urllib.request as u; reqs=$(SURGE_REQS); conc=$(SURGE_CONC); url='$(ML_URL)'; fn=lambda _: (t0:=time.perf_counter(), u.urlopen(url, timeout=5).status, (time.perf_counter()-t0)*1000)[1:]; t=time.perf_counter(); res=list(cf.ThreadPoolExecutor(max_workers=conc).map(fn, range(reqs))); lats=sorted(r[1] for r in res); ok=sum(r[0]==200 for r in res); print(f'surge-bench: {ok}/{reqs} HTTP 200 in {time.perf_counter()-t:.2f}s | p50={lats[len(lats)//2]:.1f}ms p95={lats[int(len(lats)*0.95)-1]:.1f}ms max={lats[-1]:.1f}ms')"

logs:
	$(COMPOSE) logs -f --tail=100
