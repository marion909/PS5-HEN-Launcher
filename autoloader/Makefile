# PS5 HEN Autoloader installer (offline AppCache homescreen app).
# Build runs in the PS5 payload SDK Docker image, see .github/workflows/autoloader.yml.
PYTHON ?= python3
LOADER := remote_loader
INSTALLER_COMMON := $(LOADER)/installer/common
include $(INSTALLER_COMMON)/common.mk

SDK ?= /opt/ps5-payload-sdk
CC := $(SDK)/bin/prospero-clang
STRIP := $(SDK)/bin/prospero-strip
TARGET := $(SDK)/target
CFLAGS := -Os -Wall -ffunction-sections -fdata-sections \
          -Iinclude -I$(INSTALLER_COMMON) -I$(TARGET)/include
LDFLAGS := -Wl,--gc-sections
LIBS := $(TARGET)/lib/libmicrohttpd.a -L$(TARGET)/lib -lpthread \
        -lSceNetCtl -lSceUserService -lSceSystemService -lSceAppInstUtil

EMBEDDED_H := include/embedded_blobs.h
EMBEDDED_C := include/embedded_blobs.c
EMBEDDED_ASM := build/embedded_blobs.S
REGISTRY := include/file_registry.h include/file_registry.c
SRCS := src/main.c src/http_server.c $(INSTALLER_COMMON_SRCS) $(EMBEDDED_C)
ELF := installer.elf
INSTALLER_LOGO := frontend/ps5hen/logo.png

# One version per make invocation.
ifndef BUILD_VERSION
BUILD_VERSION := $(shell $(PYTHON) tools/gen_version.py --print)
endif
export BUILD_VERSION

.PHONY: all version page blobs registry docs clean

all: $(ELF)

version:
	$(PYTHON) tools/gen_version.py

# Stage the offline page from document/en/ps5/src (chain files unchanged except
# for stripped AppCache query strings; see tools/build_page.py).
page:
	@mkdir -p build/autoloader
	$(PYTHON) tools/build_page.py \
	    --output-dir build/autoloader \
	    --version $(BUILD_VERSION)

# Generate embedded autoload.elf + HEN payload blobs + default autoload.txt.
blobs: tools/gen_embedded_blobs.py payloads/autoload.elf \
      ../artifacts/kstuff/kstuff-ng-fastrace.elf \
      ../artifacts/nexhen/nexHEN-PS5.elf \
      ../artifacts/shadowmountplus/shadowmountplus.elf \
      ../artifacts/aniketoshen-1400/daemon_1400.elf \
      ../artifacts/aniketoshen-1400/util_1400.elf \
      ../artifacts/payloadmanager/pldmgr_v0.6.6.elf
	$(PYTHON) tools/gen_embedded_blobs.py

$(EMBEDDED_C): blobs
	touch $(EMBEDDED_C)

registry: version page blobs
	rm -rf frontend/dist
	@mkdir -p frontend/dist/app/$(BUILD_VERSION)
	cp frontend/installer-page/index.html frontend/dist/
	cp $(INSTALLER_LOGO) frontend/dist/logo.png
	cp frontend/pointer/index.html frontend/dist/app/index.html
	cp -R build/autoloader/. frontend/dist/app/$(BUILD_VERSION)/
	@echo "$(BUILD_VERSION)" > frontend/dist/VERSION
	$(PYTHON) tools/gen_file_registry.py frontend/dist $(word 1,$(REGISTRY)) $(word 2,$(REGISTRY))

$(ELF): registry $(SRCS) assets/icon0.png \
        $(wildcard include/*.h) $(INSTALLER_COMMON_HEADERS)
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $(SRCS) build/embedded_blobs.S include/file_registry.c $(LIBS)
	$(STRIP) $@

docs:
	@mkdir -p ../docs
	$(PYTHON) tools/build_page.py \
	    --override-dir frontend/hosted \
	    --output-dir ../docs/jb \
	    --version $(BUILD_VERSION)

clean:
	rm -rf frontend/dist build
	rm -f $(ELF) $(REGISTRY) $(EMBEDDED_H) $(EMBEDDED_C) \
	      include/wkali_version.h assets/param.json
