.DEFAULT_GOAL := help
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:

export SER_JOBS ?= 1
SER_PORT ?= 8000

ser_output := $(CURDIR)/output
ser_external := $(CURDIR)/buildroot
ser_buildroot_version := 2025.02.12
ser_buildroot_sha256 := 9c8b7a2a14c74c934ed656988c473b1c01d869cebb5b00525104cc8a65381fb4
ser_buildroot := $(ser_output)/buildroot-$(ser_buildroot_version)
ser_archive := $(ser_buildroot).tar.xz
ser_build := $(ser_output)/zero2w
ser_images := $(ser_build)/images
ser_fragment := $(ser_external)/board/ser.config
ser_defconfig := $(ser_output)/ser_defconfig

.PHONY: image configure verify open build dev test help

image configure:
	@mkdir -p "$(ser_output)"
	exec 9>"$(ser_output)/ser-build.lock"
	if ! flock -n 9; then
		printf '%s\n' 'Já existe uma execução do build do SER neste diretório.' >&2
		exit 1
	fi
	# O Buildroot rejeita entradas com espaços ou outros caracteres de espaço em branco.
	ser_path=
	while IFS= read -r -d : entry; do
		if [[ -n "$$entry" && "$$entry" != *[[:space:]]* ]]; then
			ser_path="$${ser_path:+$$ser_path:}$$entry"
		fi
	done < <(printf '%s:' "$$PATH")
	export PATH="$${ser_path:-/usr/local/bin:/usr/bin:/bin}"
	if [[ ! -f "$(ser_archive)" ]]; then
		curl --fail --location --retry 2 --output "$(ser_archive).part" \
			"https://buildroot.org/downloads/buildroot-$(ser_buildroot_version).tar.xz"
		mv -- "$(ser_archive).part" "$(ser_archive)"
	fi
	printf '%s  %s\n' "$(ser_buildroot_sha256)" "$(ser_archive)" | sha256sum --check
	if [[ ! -f "$(ser_buildroot)/Makefile" ]]; then
		tar -xJf "$(ser_archive)" -C "$(ser_output)"
	fi
	awk -F= 'FNR==NR { if (/^BR2_/) override[$$1]=1; next } !($$1 in override)' \
		"$(ser_fragment)" "$(ser_buildroot)/configs/raspberrypizero2w_64_defconfig" > "$(ser_defconfig)"
	cat "$(ser_fragment)" >> "$(ser_defconfig)"
	make -C "$(ser_buildroot)" O="$(ser_build)" BR2_EXTERNAL="$(ser_external)" BR2_DEFCONFIG="$(ser_defconfig)" defconfig
	while IFS= read -r setting; do
		if ! grep -Fxq -- "$$setting" "$(ser_build)/.config"; then
			printf 'Buildroot não manteve a configuração: %s\n' "$$setting" >&2
			exit 1
		fi
	done < <(grep -E '^(BR2_.*=y|# BR2_.* is not set)$$' "$(ser_fragment)")
	if [[ "$@" == image ]]; then
		if [[ ! "$$SER_JOBS" =~ ^[1-9][0-9]*$$ ]]; then
			printf '%s\n' 'SER_JOBS precisa ser um inteiro positivo.' >&2
			exit 1
		fi
		make --no-print-directory build
		printf 'Build SER com até %s tarefa(s) por pacote.\n' "$$SER_JOBS"
		# A mudança de opção não invalida automaticamente pacotes já compilados.
		# Reconfigurar o WPE preserva os objetos e habilita vídeo na imagem atualizada.
		for ser_wpe in "$(ser_build)"/build/wpewebkit-*; do
			if [[ -f "$$ser_wpe/CMakeCache.txt" ]] && grep -q '^ENABLE_VIDEO:BOOL=OFF$$' "$$ser_wpe/CMakeCache.txt"; then
				rm -f -- "$$ser_wpe/.stamp_configured" "$$ser_wpe/.stamp_built" "$$ser_wpe/.stamp_target_installed" "$$ser_wpe/.stamp_staging_installed"
			fi
		done
		make -C "$(ser_buildroot)" O="$(ser_build)" BR2_JLEVEL="$$SER_JOBS" 2>&1 | tee "$(ser_output)/ser-build.log"
		cd "$(ser_images)"
		sha256sum sdcard.img > sdcard.img.sha256
	fi

verify:
	cd "$(ser_images)" && sha256sum --check sdcard.img.sha256

open: verify
	@if command -v explorer.exe >/dev/null 2>&1 && command -v wslpath >/dev/null 2>&1; then
		# O Explorer também pode retornar 1 após abrir a pasta no WSL.
		explorer.exe "$$(wslpath -w "$(ser_images)")" || [[ $$? -eq 1 ]]
	elif command -v xdg-open >/dev/null 2>&1; then
		xdg-open "$(ser_images)"
	else
		printf 'Nenhum explorador disponível. Pasta da imagem: %s\n' "$(ser_images)" >&2
		exit 1
	fi

build:
	pnpm -C ui install --frozen-lockfile
	pnpm -C ui build

dev: install build
	ROBOTVASF_SER_MODE=simulation .venv/bin/python -m uvicorn --app-dir src main:app --host 127.0.0.1 --port "$(SER_PORT)"

test: install
	PYTHONPATH=src .venv/bin/python -B -m unittest discover -s tests -v

help:
	@printf '%s\n' \
		'make image      Gera a imagem microSD do SER (SER_JOBS=1 por padrão)' \
		'make configure  Valida a configuração Buildroot do SER' \
		'make verify     Confere o SHA-256 da imagem do SER' \
		'make open       Verifica a imagem e abre sua pasta no Explorer' \
		'make build         Compila a interface do SER no host' \
		'make dev   Prepara e inicia o SER simulado na porta 8000' \
		'make test       Executa os testes Python no ambiente .venv'
	@printf '%s\n' 'make prepare | sync SER_OS=desktop|lite SER_AUDIO=hdmi|i2s' 'make status | logs | tunnel | inventory | prepare-check' 'make release RELEASE_BASE_URL=...'

.PHONY: install prepare sync status logs tunnel start stop inventory prepare-check release
-include ../../ser-desktop.local.mk
-include ../../ser.local.mk
SER_SSH_HOST ?=
export SER_OS ?= desktop
export SER_AUDIO ?= hdmi
export SER_UI_ENGINE ?= cog
export SER_UI_RENDERER ?= software
RELEASE_BASE_URL ?=

install:
	python3 -m venv .venv
	.venv/bin/python -m pip install -r requirements.txt

prepare sync: build
prepare sync status logs tunnel start stop inventory prepare-check:
	@test -n "$(SER_SSH_HOST)" || { echo 'Configure SER_SSH_HOST=usuario@host em ser.local.mk' >&2; exit 1; }
	python3 raspberry-pi-os/deploy.py $@ --os "$(SER_OS)" --audio "$(SER_AUDIO)" --host "$(SER_SSH_HOST)"

release: build
	@test -n "$(RELEASE_BASE_URL)" || { echo 'Informe RELEASE_BASE_URL=https://github.com/owner/repo/releases/download/vX.Y.Z' >&2; exit 1; }
	python3 release.py --release-base-url "$(RELEASE_BASE_URL)"
