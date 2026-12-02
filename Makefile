# JobMatch & ATS — geliştirme komutları
#
# `make setup`   → sanal ortam + panel bağımlılıkları
# `make build`   → React panelini üretir (ui/dist)
# `make serve`   → API + paneli 8000 portunda başlatır (IPv4 + IPv6)
# `make dev-ui`  → Vite geliştirme sunucusu (5173) — API'ye proxy yapar
# `make test`    → tüm backend testleri

PY ?= .venv/bin/python
PIP ?= .venv/bin/pip
NPM ?= npm

.PHONY: help setup install-deps build build-ui serve dev-ui test lint clean

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

setup: install-deps ## Sanal ortamı ve panel bağımlılıklarını kurar
	$(PIP) install -r requirements.txt
	cd ui && $(NPM) ci

install-deps: ## Python bağımlılıklarını kurar
	@test -d .venv || python3 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

build build-ui: ## React panelini derler (ui/dist)
	cd ui && $(NPM) run build

serve: ## API + paneli 8000 portunda başlatır (IPv4 0.0.0.0 ve IPv6 [::])
	$(PY) serve.py

dev-ui: ## Vite geliştirme sunucusunu başlatır (5173)
	cd ui && $(NPM) run dev

test: ## Tüm testleri çalıştırır (backend + panel)
	$(PY) -m pytest -q
	cd ui && $(NPM) test

lint: ## Panel tip kontrolü
	cd ui && $(NPM) run typecheck

clean: ## Derleme ve önbellek dosyalarını temizler
	rm -rf ui/dist ui/*.tsbuildinfo .pytest_cache
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
