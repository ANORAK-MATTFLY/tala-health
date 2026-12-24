# TALA Health — common tasks. Run `make help`.
PY := backend/.venv/bin/python
HOST ?= 127.0.0.1
PORT ?= 8000
# uv runs the project environment in backend/.venv; ignore any other virtualenv active in the shell.
unexport VIRTUAL_ENV

.PHONY: help setup hooks run account test research-test test-model lint format cmmd-data evaluate demo-cases client-run client-test server-bundle hospital-server-bundle client-dmg central-test audit sign-release sign-model

help:  ## List tasks
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

hooks:  ## Install the git hook that refuses a push to master (changes go through a pull request)
	install -m 755 .githooks/pre-push "$$(git rev-parse --git-path hooks)/pre-push"

setup: hooks  ## Fetch third-party code and create the backend environment (weights: see docs/setup.md)
	./scripts/fetch_third_party.sh
	cd backend && uv sync --extra research

run:  ## Start the server on http://$(HOST):$(PORT) (HOST=0.0.0.0 to share on the network)
	cd backend && uv run --frozen python manage.py migrate --verbosity 0
	cd backend && uv run --frozen uvicorn tala.api.asgi:application --host $(HOST) --port $(PORT)

account:  ## Create an account (asks for a name, a role and a 4-digit PIN)
	cd backend && uv run --frozen python manage.py migrate --verbosity 0
	cd backend && uv run --frozen python manage.py create_account

test:  ## Fast tests (domain, use cases, HTTP) with fake models
	cd backend && uv run --frozen pytest -q -m "not model and not central"

research-test:  ## Tests of the retraining on a hospital's images, with made-up figures
	cd backend && uv run --frozen --extra research pytest -q ../research/tests

test-model:  ## Slow test: the real model on the demo cases
	cd backend && uv run --frozen pytest -q -m model

central-test:  ## TALA Central: types, tests, build, then the hospital side against it
	cd central && pnpm install --frozen-lockfile && pnpm next typegen && pnpm check && pnpm test && pnpm build
	cd backend && uv run --frozen pytest -q -m central

audit:  ## Known vulnerabilities in the libraries we install (asks pypi.org and npm)
	cd backend && uv export --frozen --quiet --no-hashes --all-extras --all-groups --no-emit-project --no-emit-package mammofm \
		--output-file .audit.txt && uvx pip-audit==2.10.1 --requirement .audit.txt --no-deps --disable-pip --desc off; \
		status=$$?; rm -f .audit.txt; exit $$status
	cd central && pnpm audit --audit-level moderate

lint:  ## Static checks
	cd backend && uv run --frozen ruff check src tests ../research

format:  ## Auto-format
	cd backend && uv run --frozen ruff check --fix src tests ../research && uv run --frozen ruff format src tests ../research

cmmd-data:  ## Download all of CMMD (~23 GB) and score every image once (~1.5 h)
	$(PY) research/cmmd/fetch_extended.py
	$(PY) research/cmmd/extract_features.py

evaluate:  ## Measure on all of CMMD and rewrite the model card (backend/config/models)
	$(PY) research/cmmd/evaluate.py

demo-cases:  ## Rebuild artifacts/demo_cases from the evaluation
	$(PY) research/cmmd/build_demo_cases.py

client-run:  ## Start the desktop app (macOS) in development mode; the server must be running (make run)
	cd client && flutter run -d macos

client-test:  ## Desktop app tests, with a fake server
	cd client && flutter analyze && flutter test

# $$VERSION, not $(VERSION): the shell reads them from the environment, so the notes can hold quotes.
sign-release:  ## Sign a published version for the hospitals: VERSION=1.2.0 NOTES="Ce qui change"
	@[ -n "$$VERSION" ] && [ -n "$$NOTES" ] || { echo 'make sign-release VERSION=1.2.0 NOTES="Ce qui change"'; exit 1; }
	cd backend && uv run --frozen python ../packaging/sign_release.py release "$$VERSION" "$$NOTES"

sign-model:  ## Sign a published model for the hospitals: VERSION=1.1.0 NOTES="Ce qui change"
	@[ -n "$$VERSION" ] && [ -n "$$NOTES" ] || { echo 'make sign-model VERSION=1.1.0 NOTES="Ce qui change"'; exit 1; }
	cd backend && uv run --frozen python ../packaging/sign_release.py model "$$VERSION" "$$NOTES"

# Its own environment, without the research and test packages. $(CURDIR) because uv runs in backend/.
server-bundle: export UV_PROJECT_ENVIRONMENT := $(CURDIR)/backend/.venv-package
server-bundle:  ## Package the server to run without Python (packaging/dist/tala-server), and check it
	scripts/fetch_redis.sh
	scripts/fetch_sybil_weights.sh
	cd backend && uv sync --frozen --no-default-groups --group package
	cd backend && uv run --frozen --no-sync pyinstaller --noconfirm --log-level WARN \
		--distpath ../packaging/dist --workpath ../packaging/build ../packaging/tala_server.spec
	cd backend && uv run --frozen --no-sync python ../packaging/build_model.py ../packaging/dist/tala-server/_internal/model
	cd backend && uv run --frozen --no-sync python ../packaging/smoke_test.py ../packaging/dist/tala-server/tala-server

hospital-server-bundle: export UV_PROJECT_ENVIRONMENT := $(CURDIR)/backend/.venv-package
hospital-server-bundle:  ## Package the hospital server (accounts for several computers, no model), and check it
	cd backend && uv sync --frozen --no-default-groups --group package
	cd backend && uv run --frozen --no-sync pyinstaller --noconfirm --log-level WARN \
		--distpath ../packaging/dist --workpath ../packaging/build ../packaging/tala_hospital_server.spec
	cd backend && uv run --frozen --no-sync python ../packaging/smoke_test_hospital_server.py \
		../packaging/dist/tala-hospital-server/tala-hospital-server

client-dmg: server-bundle  ## Build the macOS installers: client/build/TALA-Health.dmg, and TALA-Health-Update.dmg without the model
	cd client && flutter build macos --release $(FLUTTER_BUILD_ARGS)
	WITHOUT_MODEL=1 packaging/make_dmg.sh client/build/macos/Build/Products/Release/tala_health.app client/build/TALA-Health-Update.dmg
	packaging/make_dmg.sh client/build/macos/Build/Products/Release/tala_health.app client/build/TALA-Health.dmg
