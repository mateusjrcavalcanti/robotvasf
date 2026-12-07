.DEFAULT_GOAL := help
SPW_HOST ?= 127.0.0.1
SPW_PORT ?= 5173
SER_TRANSPORT ?= simulation
SER_PORT ?= 8000
export VITE_SER_SIMULATION_URL := ws://127.0.0.1:$(SER_PORT)/simulation/gatt
ifneq ($(filter $(SER_TRANSPORT),simulation ble),$(SER_TRANSPORT))
$(error SER_TRANSPORT deve ser simulation ou ble)
endif
export VITE_SER_TRANSPORT := $(SER_TRANSPORT)
.PHONY: install dev build test integration ser-test-install pages help

install:
	pnpm install --frozen-lockfile
dev: install
	pnpm dev --host "$(SPW_HOST)" --port "$(SPW_PORT)" --strictPort
build: install
	pnpm build
ser-test-install:
	+$(MAKE) -C ../ser install
test: install ser-test-install
	pnpm test
integration: install ser-test-install
	pnpm test:ser
	pnpm exec vitest run tests/conformance
pages:
	python3 pages.py --destination dist
help:
	@printf '%s\n' 'make install | dev | build | test | integration | pages' \
	'SER_TRANSPORT=simulation (padrão) ou ble; SPW_PORT=5173.'
