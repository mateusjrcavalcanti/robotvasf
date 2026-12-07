.DEFAULT_GOAL := help
SHELL := /bin/bash
monorepo_dir := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
.PHONY: install dev dev-simulated build test check help

install:
	+$(MAKE) -C "$(monorepo_dir)/apps/ser" install
	+$(MAKE) -C "$(monorepo_dir)/apps/spw" install
	+$(MAKE) -C "$(monorepo_dir)/apps/modules" install

dev:
	+$(MAKE) -C "$(monorepo_dir)/apps/ser" sync
	+$(MAKE) -C "$(monorepo_dir)/apps/spw" dev SER_TRANSPORT=ble

dev-simulated:
	@set -eu; \
	ser_pid=; spw_pid=; \
	cleanup() { trap - EXIT INT TERM; for pid in $$ser_pid $$spw_pid; do kill -TERM -- -$$pid 2>/dev/null || true; done; wait 2>/dev/null || true; }; \
	trap cleanup EXIT; trap 'exit 130' INT; trap 'exit 143' TERM; \
	setsid $(MAKE) -C "$(monorepo_dir)/apps/ser" dev & ser_pid=$$!; \
	setsid $(MAKE) -C "$(monorepo_dir)/apps/spw" dev SER_TRANSPORT=simulation & spw_pid=$$!; \
	wait -n $$ser_pid $$spw_pid

build:
	+$(MAKE) -C "$(monorepo_dir)/apps/ser" build
	+$(MAKE) -C "$(monorepo_dir)/apps/spw" build
	+$(MAKE) -C "$(monorepo_dir)/apps/modules" build

test:
	+$(MAKE) -C "$(monorepo_dir)/apps/ser" test
	+$(MAKE) -C "$(monorepo_dir)/apps/spw" test integration
	+$(MAKE) -C "$(monorepo_dir)/apps/modules" test

check:
	+$(MAKE) -C "$(monorepo_dir)/apps/ser" build test
	+$(MAKE) -C "$(monorepo_dir)/apps/spw" build test integration
	+$(MAKE) -C "$(monorepo_dir)/apps/modules" test

ser-%:
	+$(MAKE) -C "$(monorepo_dir)/apps/ser" $*
spw-%:
	+$(MAKE) -C "$(monorepo_dir)/apps/spw" $*
modules-%:
	+$(MAKE) -C "$(monorepo_dir)/apps/modules" $*

help:
	@printf '%s\n' 'make install | dev | dev-simulated | build | test | check' \
	'dev: sincroniza o SER real configurado e inicia o SPW com BLE.' \
	'dev-simulated: inicia SER e SPW locais em simulação; Ctrl+C encerra ambos.' \
	'build: valida SER Qt, compila SPW e o perfil ESP32 padrão; todos os perfis: make modules-build-all.' \
	'Imagem do SO: make ser-image.' \
	'Por app: make ser-<comando>, spw-<comando>, modules-<comando>.' \
	'Pi Desktop/Lite: make ser-prepare (primeira vez), make ser-sync (alterações); SER_OS=desktop|lite.' \
	'Ajuda por app: make ser-help, spw-help, modules-help.'
