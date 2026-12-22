# Symposium. The only targets are lint, test, build and deploy-local.
#   make lint           the API's generated code against api/openapi.yaml, ruff over all
#                       Python, then the toolchain's conformance suite
#   make test           lint, then the API contract's OpenAPI lint (node and npx), then the
#                       data server's image build, pinned Kubernetes tools and chart package,
#                       then every suite side by side (make/side-by-side.mk): the data
#                       server's unit and integration suites, its Helm chart's live test on a
#                       throwaway kind cluster, and the top-level suite against that same image.
#                       It is the single gate.
#                       DOCKER=false runs only the suites that need no container
#                       (tests/skills/test_agent_process.py, test_sessions.py, test_runtime.py,
#                       and tests/api)
#                       Both forms also hold the clone's unit tests to 95% branch coverage of
#                       skills/symposium/scripts/clone_goal.py (clone-coverage)
#                       MAX_PER_TEST_WAIT (seconds, default 120) is the one limit on any wait
#                       in any suite: reaching it means something hung
#   make build          lint, then dist/symposium_skill-<version>.zip: one folder, symposium/,
#                       the skill with the symposium-data CLI inside it
#                       VERSION=<semver> names the zip and is stamped into the skill's
#                       frontmatter (metadata.version); the release job passes the tag's, and
#                       a build given none says 0.0.0-dev
#   make deploy-local   build, then install the skill from the zip into $(SKILLS)
# The data server has its own Makefile: make -C data-server test runs its suites alone.

UV := uv run --project data-server/service --frozen
# The image the data server's Makefile builds (its test, or build-docker): the top-level suites
# run against the same one.
IMAGE := ndexbio/symposium-data
TAG := $(shell sed -n 's/^version = "\(.*\)"/\1/p' data-server/service/pyproject.toml)
# The top-level suite (tests/): the CLI's tests, then the skill's, on one container, then the
# API contract's, which need none.
SUITES := tests/symposium-data tests/skills tests/api
# DOCKER=false (CI's Windows job): only the suites that need no container
DOCKER ?= true
# The one limit, in seconds, on any wait in any test suite (SYMPOSIUM_TEST_MAX_WAIT to them)
MAX_PER_TEST_WAIT ?= 120
NO_DOCKER_SUITES := tests/skills/test_agent_process.py tests/skills/test_sessions.py \
	tests/skills/test_runs.py tests/skills/test_goal_chooser.py tests/skills/test_publishing.py \
	tests/skills/test_goal_supersede.py tests/skills/test_clone_goal.py tests/skills/test_help.py \
	tests/skills/test_long_running.py tests/skills/test_watch_primitives.py \
	tests/skills/test_runtime.py tests/skills/test_local_server_docs.py \
	tests/skills/test_session_folder_docs.py \
	tests/skills/test_procedures.py tests/skills/test_ask_the_record.py tests/api \
	tests/symposium-data/test_eligible.py tests/symposium-data/test_keystore.py
# The OpenAPI linter for the API contract (api/openapi.yaml), pinned; it runs through npx.
REDOCLY := 2.59.0
# names the zip and is stamped into skills/symposium/SKILL.md's frontmatter by the build;
# release.yml passes the release tag's version, and a local build stays 0.0.0-dev
VERSION ?= 0.0.0-dev
BUNDLE := dist/symposium_skill-$(VERSION).zip
SKILLS ?= $(HOME)/.claude/skills

include make/side-by-side.mk

.PHONY: lint api-lint test clone-coverage data-suites chart-e2e top-suite build deploy-local

# set while `test` runs: it has made the image, the tools and the chart package once, so the
# data server's chart-e2e takes them as made
export PREBUILT
test: PREBUILT := 1

lint:
	$(UV) python data-server/service/codegen/generate.py --check
	$(UV) ruff check .
	$(UV) ruff format --check data-server tools/symposium-data tests skills
	cd tools && python3 conformance.py

api-lint:
	npx --yes @redocly/cli@$(REDOCLY) lint --config api/redocly.yaml api/openapi.yaml

ifeq ($(DOCKER),false)
test:
	SYMPOSIUM_TEST_DOCKER=false SYMPOSIUM_TEST_MAX_WAIT=$(MAX_PER_TEST_WAIT) \
		$(UV) pytest -c tests/pytest.ini $(NO_DOCKER_SUITES)
	$(MAKE) clone-coverage
else
# the lints first, so either fails before anything is built; then what every suite shares,
# made once; then the suites, side by side
test: lint api-lint clone-coverage
	$(MAKE) -C data-server lint build-docker k8s-tools helm-package
	$(call side_by_side,data-suites chart-e2e top-suite)
endif

# the clone's unit tests, which need no container, held to 95% branch coverage of the script
clone-coverage:
	SYMPOSIUM_TEST_DOCKER=false $(UV) pytest -c tests/pytest.ini -q -p no:cacheprovider \
		tests/skills/test_clone_goal.py --cov=clone_goal --cov-branch \
		--cov-report=term-missing --cov-fail-under=95

data-suites:
	$(MAKE) -C data-server service-suites MAX_PER_TEST_WAIT=$(MAX_PER_TEST_WAIT)

chart-e2e:
	$(MAKE) -C data-server chart-e2e MAX_PER_TEST_WAIT=$(MAX_PER_TEST_WAIT)

top-suite:
	SYMPOSIUM_DATA_TEST_IMAGE=$(IMAGE):$(TAG) SYMPOSIUM_DATA_TEST_VERSION=$(TAG) \
		SYMPOSIUM_TEST_MAX_WAIT=$(MAX_PER_TEST_WAIT) $(UV) pytest -c tests/pytest.ini $(SUITES)

build: lint
	python3 tools/bundle.py $(BUNDLE) $(VERSION)

# Installs from the built zip, not the working copy, so what runs locally is what ships. It
# removes before extracting, so a file dropped from the zip does not live on in the install.
# The build's checks print only when one fails, and then nothing is installed.
deploy-local:
	@test -n "$(SKILLS)" || { echo "deploy-local: SKILLS is empty; refusing"; exit 1; }
	@log=$$(mktemp) && trap 'rm -f "$$log"' EXIT && \
		$(MAKE) --no-print-directory build > "$$log" 2>&1 || \
		{ cat "$$log"; echo "deploy-local: the checks failed; the skill was not installed"; exit 1; }
	@staging=$$(mktemp -d) && trap 'rm -rf "$$staging"' EXIT && \
		python3 -m zipfile -e $(BUNDLE) "$$staging" && \
		rm -rf "$(SKILLS)/symposium" && \
		mkdir -p "$(SKILLS)" && \
		mv "$$staging/symposium" "$(SKILLS)/symposium"
	@echo "/symposium skill installed in $(SKILLS)/symposium"
	@echo "  usage: /symposium <setup|bootstrap|use|publish|sync|gate|validate|serve|port|admin-config|…> [options]    e.g. /symposium setup --invite-file <file>"
	@echo "  full instructions: $(SKILLS)/symposium/README.md"
