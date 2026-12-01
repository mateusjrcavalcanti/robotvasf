.DEFAULT_GOAL := build
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:

SER_MODULE_TYPE ?= padrao
SER_MODULES_JOBS ?= 1
ser_default_padrao := 1
ser_default_ambiental := 3
ser_default_infravermelho := 8
ser_default_motor_de_passo := 16
ser_default_servomotor := 32
SER_MODULE_ADDRESS ?= $(ser_default_$(SER_MODULE_TYPE))
ser_profile := $(SER_MODULE_TYPE)-$(SER_MODULE_ADDRESS)
ser_profile_config := $(CURDIR)/output/config/$(ser_profile)
ser_profile_build := $(CURDIR)/output/build/$(ser_profile)
ser_idf := $(CURDIR)/output/esp-idf-v5.4.2
export IDF_TOOLS_PATH := $(CURDIR)/output/espressif-tools
export PIP_CACHE_DIR := $(CURDIR)/output/pip-cache

.PHONY: install build build-all flash monitor check test help

install:
	@mkdir -p output
	if [[ ! -f "$(ser_idf)/export.sh" ]]; then
		git clone --depth 1 --branch v5.4.2 --recursive --shallow-submodules https://github.com/espressif/esp-idf.git "$(ser_idf)"
	fi
	"$(ser_idf)/install.sh" esp32

build flash monitor:
	@test -f "$(ser_idf)/export.sh" || { printf '%s\n' 'Prepare o SDK com make modules-install na raiz do monorepo.' >&2; exit 1; }
	source "$(ser_idf)/export.sh" >/dev/null
	case "$(SER_MODULE_TYPE)" in
		padrao) ser_symbol=PADRAO; ser_min=1; ser_max=2 ;;
		ambiental) ser_symbol=AMBIENTAL; ser_min=3; ser_max=6 ;;
		infravermelho) ser_symbol=INFRARED; ser_min=8; ser_max=11 ;;
		motor_de_passo) ser_symbol=STEPPER; ser_min=16; ser_max=31 ;;
		servomotor) ser_symbol=SERVO; ser_min=32; ser_max=47 ;;
		*) printf '%s\n' 'Tipo de módulo SER inválido.' >&2; exit 1 ;;
	esac
	[[ "$(SER_MODULE_ADDRESS)" =~ ^[0-9]+$$ && "$(SER_MODULES_JOBS)" =~ ^[1-9][0-9]*$$ ]] || { printf '%s\n' 'Endereço e paralelismo devem ser inteiros.' >&2; exit 1; }
	(( $(SER_MODULE_ADDRESS) >= ser_min && $(SER_MODULE_ADDRESS) <= ser_max )) || { printf '%s\n' 'Endereço fora da faixa do tipo.' >&2; exit 1; }
	mkdir -p "$(ser_profile_config)"
	printf 'CONFIG_ROBOTVASF_MODULE_%s=y\nCONFIG_ROBOTVASF_ADDRESS=%s\n' "$$ser_symbol" "$(SER_MODULE_ADDRESS)" > "$(ser_profile_config)/defaults"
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
	@mkdir -p output/tests
	gcc -std=c11 -Wall -Wextra -Werror -I main tests/test_frame.c main/robotvasf_frame.c -o output/tests/ser-frame-test
	output/tests/ser-frame-test
	gcc -std=c11 -Wall -Wextra -Werror -I main tests/test_module.c main/robotvasf_module.c -o output/tests/ser-module-test
	output/tests/ser-module-test

check: test build-all

build-all:
	@set -e
	for ser_type in padrao ambiental infravermelho motor_de_passo servomotor; do
		case "$$ser_type" in padrao) ser_address=1 ;; ambiental) ser_address=3 ;; infravermelho) ser_address=8 ;; motor_de_passo) ser_address=16 ;; servomotor) ser_address=32 ;; esac
		$(MAKE) build SER_MODULE_TYPE="$$ser_type" SER_MODULE_ADDRESS="$$ser_address"
	done

help:
	@printf '%s\n' 'make install | build | build-all | test | check | flash | monitor' \
	'build-all compila os cinco perfis; build usa SER_MODULE_TYPE e SER_MODULE_ADDRESS.'
