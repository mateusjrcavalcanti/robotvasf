#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include "generated_catalog.h"

typedef struct {
    uint8_t type, first, last, capabilities, infrared_channels;
    const char *key;
    uint8_t max_per_board;
} robotvasf_module_definition;

bool robotvasf_module_for_address(uint8_t address, robotvasf_module_definition *out);

typedef struct {
    uint8_t address;
    uint8_t resource_index;
    robotvasf_module_definition definition;
} robotvasf_module_instance;

/* Retorna zero se a configuração estiver vazia, inválida ou contiver recursos sobrepostos. */
size_t robotvasf_module_layout_parse(const char *layout, robotvasf_module_instance *out, size_t capacity);
