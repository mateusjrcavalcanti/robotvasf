.DEFAULT_GOAL := help
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.ONESHELL:

export SER_JOBS ?= 1
SER_PORT ?= 8000

ser_output := $(CURDIR)/output
ser_workspace := /var/tmp/robotvasf-ser-build-$(shell id -u)
ser_external := $(ser_workspace)/ser/buildroot
ser_buildroot_version := 2025.02.12
ser_buildroot_sha256 := 9c8b7a2a14c74c934ed656988c473b1c01d869cebb5b00525104cc8a65381fb4
ser_buildroot := $(ser_workspace)/buildroot-$(ser_buildroot_version)
ser_archive := $(ser_output)/buildroot-$(ser_buildroot_version).tar.xz
ser_build := $(ser_workspace)/zero2w
ser_images := $(ser_output)/zero2w/images
ser_fragment := $(CURDIR)/buildroot/board/ser.config
ser_defconfig := $(ser_workspace)/ser_defconfig

.PHONY: image configure verify open build dev test help

image configure:
	@mkdir -p "$(ser_output)" "$(ser_workspace)/ser/output"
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
	rsync -a --delete "$(CURDIR)/buildroot/" "$(ser_external)/"
	for source in src ui storage hardware raspberry-pi-os; do
		mkdir -p "$(ser_workspace)/ser/$$source"
		rsync -a --delete --exclude='__pycache__/' --exclude='*.pyc' "$(CURDIR)/$$source/" "$(ser_workspace)/ser/$$source/"
	done
	if [[ ! -f "$(ser_archive)" ]]; then
		curl --fail --location --retry 2 --output "$(ser_archive).part" \
			"https://buildroot.org/downloads/buildroot-$(ser_buildroot_version).tar.xz"
		mv -- "$(ser_archive).part" "$(ser_archive)"
	fi
	printf '%s  %s\n' "$(ser_buildroot_sha256)" "$(ser_archive)" | sha256sum --check
	if [[ ! -f "$(ser_buildroot)/Makefile" ]]; then
		tar -xJf "$(ser_archive)" -C "$(ser_workspace)"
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
		python3 "$(ser_external)/board/qt_wheels.py" download "$(ser_output)/qt-wheels"
		rsync -a --delete "$(ser_output)/qt-wheels/" "$(ser_workspace)/ser/output/qt-wheels/"
		printf 'Build SER com até %s tarefa(s) por pacote.\n' "$$SER_JOBS"
		make -C "$(ser_buildroot)" O="$(ser_build)" BR2_JLEVEL="$$SER_JOBS" 2>&1 | tee "$(ser_output)/ser-build.log"
		mkdir -p "$(ser_images)"
		cp -- "$(ser_build)/images/sdcard.img" "$(ser_images)/sdcard.img"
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
	@python3 generate_catalog.py --check
	@test -f ui/Main.qml -a -f ui/ExecutionView.qml -a -f ui/assets/wallpaper.png
	@python3 -m compileall -q src ui raspberry-pi-os update

dev: install build
	ROBOTVASF_SER_MODE=simulation .venv/bin/python -m uvicorn --app-dir src main:app --host 127.0.0.1 --port "$(SER_PORT)"

test: install
	@python3 generate_catalog.py --check
	PYTHONPATH=src .venv/bin/python -B -m unittest discover -s tests -v

help:
	@printf '%s\n' \
		'make image      Gera a imagem microSD do SER (SER_JOBS=1 por padrão)' \
		'make configure  Valida a configuração Buildroot do SER' \
		'make verify     Confere o SHA-256 da imagem do SER' \
		'make open       Verifica a imagem e abre sua pasta no Explorer' \
		'make build         Valida catálogo, Python e ativos Qt do SER' \
		'make dev   Prepara e inicia o SER simulado na porta 8000' \
		'make test       Executa os testes Python no ambiente .venv'
	@printf '%s\n' 'make prepare | sync SER_OS=desktop|lite SER_AUDIO=i2s|hdmi (i2s padrão)' 'make status | logs | tunnel | inventory | prepare-check' 'make release RELEASE_BASE_URL=...'

.PHONY: install prepare sync status logs tunnel start stop inventory prepare-check release
-include ../../ser-desktop.local.mk
-include ../../ser.local.mk
SER_SSH_HOST ?=
export SER_OS ?= desktop
export SER_AUDIO ?= i2s
export SER_UI_ENGINE ?= qt
RELEASE_BASE_URL ?=

install:
	python3 -m venv --system-site-packages .venv
	.venv/bin/python -m pip install -r requirements.txt

prepare sync: build
prepare sync status logs tunnel start stop inventory prepare-check:
	@test -n "$(SER_SSH_HOST)" || { echo 'Configure SER_SSH_HOST=usuario@host em ser.local.mk' >&2; exit 1; }
	python3 raspberry-pi-os/deploy.py $@ --os "$(SER_OS)" --audio "$(SER_AUDIO)" --host "$(SER_SSH_HOST)"

release: build
	@test -n "$(RELEASE_BASE_URL)" || { echo 'Informe RELEASE_BASE_URL=https://github.com/owner/repo/releases/download/vX.Y.Z' >&2; exit 1; }
	python3 release.py --release-base-url "$(RELEASE_BASE_URL)"
