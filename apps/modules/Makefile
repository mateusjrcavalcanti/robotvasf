.DEFAULT_GOAL := build
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:

SER_MODULE_TYPE ?=
SER_MODULES_JOBS ?= 1
ser_default_layout := ambiental:3,infravermelho:8,infravermelho:9,motor_de_passo:16,servomotor:32
ser_default_ambiental := 3
ser_default_infravermelho := 8
ser_default_motor_de_passo := 16
ser_default_servomotor := 32
SER_MODULE_ADDRESS ?= $(ser_default_$(SER_MODULE_TYPE))
SER_MODULE_LAYOUT ?=
ser_layout := $(if $(SER_MODULE_LAYOUT),$(SER_MODULE_LAYOUT),$(if $(SER_MODULE_TYPE),$(SER_MODULE_TYPE):$(SER_MODULE_ADDRESS),$(ser_default_layout)))
comma := ,
ser_profile := layout-$(subst :,-,$(subst $(comma),-,$(ser_layout)))
ser_profile_config := $(CURDIR)/output/config/$(ser_profile)
ser_profile_build := $(CURDIR)/output/build/$(ser_profile)
ser_idf := $(CURDIR)/output/esp-idf-v5.4.2
export IDF_TOOLS_PATH := $(CURDIR)/output/espressif-tools
export PIP_CACHE_DIR := $(CURDIR)/output/pip-cache

.PHONY: install build build-all flash monitor check test help layout-check

install:
	@mkdir -p output
	if [[ ! -f "$(ser_idf)/export.sh" ]]; then
		git clone --depth 1 --branch v5.4.2 --recursive --shallow-submodules https://github.com/espressif/esp-idf.git "$(ser_idf)"
	fi
	"$(ser_idf)/install.sh" esp32

build flash monitor:
	@python3 generate_catalog.py --check
	@python3 configure.py "$(ser_layout)" >/dev/null
	@test -f "$(ser_idf)/export.sh" || { printf '%s\n' 'Prepare o SDK com make modules-install na raiz do monorepo.' >&2; exit 1; }
	source "$(ser_idf)/export.sh" >/dev/null
	[[ "$(SER_MODULES_JOBS)" =~ ^[1-9][0-9]*$$ ]] || { printf '%s\n' 'Paralelismo deve ser inteiro positivo.' >&2; exit 1; }
	mkdir -p "$(ser_profile_config)"
	python3 configure.py "$(ser_layout)" > "$(ser_profile_config)/defaults"
	if [[ "$@" == build ]]; then
		if [[ -f "$(ser_profile_build)/CMakeCache.txt" ]] && ! grep -Fxq 'CMAKE_HOME_DIRECTORY:INTERNAL=$(CURDIR)' "$(ser_profile_build)/CMakeCache.txt"; then
			mkdir -p "$(CURDIR)/output/previous-builds"
			ser_previous="$(CURDIR)/output/previous-builds/$(ser_profile)-$$(date -u +%Y%m%dT%H%M%S)"
			mv -- "$(ser_profile_build)" "$$ser_previous"
			printf 'Build anterior preservado em %s; reconfigurando para o diretório atual.\n' "$$ser_previous"
		fi
		idf.py -B "$(ser_profile_build)" -D "SDKCONFIG=$(ser_profile_config)/sdkconfig" -D "SDKCONFIG_DEFAULTS=$(CURDIR)/sdkconfig.defaults;$(ser_profile_config)/defaults" reconfigure
		ninja -C "$(ser_profile_build)" -j"$(SER_MODULES_JOBS)"
		cd "$(ser_profile_build)"
		sha256sum robotvasf_esp32.bin > robotvasf_esp32.bin.sha256
	else
		if [[ -f "$(ser_profile_build)/CMakeCache.txt" ]] && ! grep -Fxq 'CMAKE_HOME_DIRECTORY:INTERNAL=$(CURDIR)' "$(ser_profile_build)/CMakeCache.txt"; then
			printf '%s\n' 'O perfil foi compilado em outro caminho. Execute make modules-build para reconfigurá-lo antes de gravar/monitorar.' >&2
			exit 1
		fi
		[[ -n "$(PORT)" ]] || { printf '%s\n' 'Informe PORT=/dev/ttyUSB0.' >&2; exit 1; }
		test -f "$(ser_profile_build)/robotvasf_esp32.bin" || { printf '%s\n' 'Compile o perfil antes de gravar ou monitorar.' >&2; exit 1; }
		idf.py -B "$(ser_profile_build)" -p "$(PORT)" "$@"
	fi

test:
	@python3 generate_catalog.py --check
	@mkdir -p output/tests
	gcc -std=c11 -Wall -Wextra -Werror -I main/communication tests/test_frame.c main/communication/frame.c main/communication/replay.c -o output/tests/ser-frame-test
	output/tests/ser-frame-test
	gcc -std=c11 -Wall -Wextra -Werror -I main/communication tests/test_spi_state.c main/communication/spi_state.c main/communication/frame.c -o output/tests/ser-spi-state-test
	output/tests/ser-spi-state-test
	gcc -std=c11 -Wall -Wextra -Werror -I main/modules tests/test_module.c main/modules/catalog.c -o output/tests/ser-module-test
	output/tests/ser-module-test
	gcc -std=c11 -Wall -Wextra -Werror -I main/modules tests/test_events_motion.c main/modules/event_filter.c main/modules/motion.c -lm -o output/tests/ser-events-motion-test
	output/tests/ser-events-motion-test
	python3 -m unittest tests/test_configure.py -q

layout-check:
	@python3 configure.py "$(ser_layout)"

check: test build-all

build-all:
	@set -e
	for ser_type in ambiental infravermelho motor_de_passo servomotor; do
		case "$$ser_type" in ambiental) ser_address=3 ;; infravermelho) ser_address=8 ;; motor_de_passo) ser_address=16 ;; servomotor) ser_address=32 ;; esac
		$(MAKE) build SER_MODULE_TYPE="$$ser_type" SER_MODULE_ADDRESS="$$ser_address"
	done
	$(MAKE) build SER_MODULE_LAYOUT=$(ser_default_layout)

help:
	@printf '%s\n' 'make install | build | build-all | test | check | flash | monitor' \
	'build usa todos os recursos por padrão; SER_MODULE_LAYOUT=ambiental:3,infravermelho:8 escolhe uma lista; SER_MODULE_TYPE e SER_MODULE_ADDRESS escolhem um único módulo.' \
	'build-all compila quatro perfis individuais e o combinado.'
