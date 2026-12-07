#include "catalog.h"
#include <string.h>

static const robotvasf_module_definition definitions[] = {
    ROBOTVASF_CATALOG_ROWS
};

bool robotvasf_module_for_address(uint8_t address, robotvasf_module_definition *out)
{
    for (unsigned i = 0; i < sizeof definitions / sizeof definitions[0]; ++i) {
        if (address >= definitions[i].first && address <= definitions[i].last) {
            *out = definitions[i];
            return true;
        }
    }
    return false;
}

size_t robotvasf_module_layout_parse(const char *layout, robotvasf_module_instance *out, size_t capacity)
{
    if (!layout || !*layout || !out || !capacity || capacity > ROBOTVASF_MAX_LOGICAL_MODULES) return 0;
    size_t count = 0;
    uint8_t used_capabilities = 0;
    uint8_t infrared_count = 0;
    const char *cursor = layout;
    while (*cursor) {
        const char *separator = strchr(cursor, ':');
        if (!separator || separator == cursor || count == capacity) return 0;
        uint8_t type = 0;
        for (size_t index = 0; index < sizeof definitions / sizeof definitions[0]; ++index) {
            if ((size_t)(separator - cursor) == strlen(definitions[index].key) &&
                memcmp(cursor, definitions[index].key, separator - cursor) == 0) {
                type = definitions[index].type;
                break;
            }
        }
        if (!type) return 0;
        const char *end = separator + 1;
        if (*end < '0' || *end > '9') return 0;
        unsigned address = 0;
        while (*end >= '0' && *end <= '9') {
            if (address > 25) return 0;
            address = address * 10 + (unsigned)(*end - '0');
            if (address > 255) return 0;
            ++end;
        }
        if (*end && *end != ',') return 0;
        robotvasf_module_definition definition;
        if (!robotvasf_module_for_address((uint8_t)address, &definition) || definition.type != type) return 0;
        if (definition.type == ROBOTVASF_INFRARED_TYPE_ID) {
            if (infrared_count >= definition.max_per_board) return 0;
        } else if (used_capabilities & definition.capabilities) return 0;
        for (size_t index = 0; index < count; ++index)
            if (out[index].address == address) return 0;
        out[count++] = (robotvasf_module_instance){.address = (uint8_t)address,
            .resource_index = definition.type == ROBOTVASF_INFRARED_TYPE_ID ? infrared_count++ : 0,
            .definition = definition};
        if (definition.type != ROBOTVASF_INFRARED_TYPE_ID) used_capabilities |= definition.capabilities;
        if (!*end) break;
        cursor = end + 1;
        if (!*cursor) return 0;
    }
    return count;
}
