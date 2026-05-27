VENV = /Users/mohanrajdavala/Desktop/NeysaAI/Projects/.pro
PYTHON = $(VENV)/bin/python
PIP = $(VENV)/bin/pip

.PHONY: setup ingest run test health query

setup:
	$(PIP) install -r requirements.txt
	@echo "✅ Dependencies installed"

ingest:
	cd /Users/mohanrajdavala/Desktop/NeysaAI/Projects/agent_atlas && \
	OLLAMA_MODELS=/Users/mohanrajdavala/Desktop/NeysaAI/Projects/models \
	$(PYTHON) scripts/ingest.py
	@echo "✅ RAG ingestion complete"

run:
	cd /Users/mohanrajdavala/Desktop/NeysaAI/Projects/agent_atlas && \
	OLLAMA_MODELS=/Users/mohanrajdavala/Desktop/NeysaAI/Projects/models \
	$(PYTHON) -m src.agent_atlas.main

test:
	cd /Users/mohanrajdavala/Desktop/NeysaAI/Projects/agent_atlas && \
	$(VENV)/bin/pytest tests/ -v

health:
	curl -s http://localhost:8080/health | python3 -m json.tool

query:
	@read -p "Question: " q; \
	curl -s -X POST http://localhost:8080/query \
	  -H "Content-Type: application/json" \
	  -d "{\"question\": \"$$q\"}" | python3 -m json.tool
