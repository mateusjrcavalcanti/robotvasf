#pragma once
#include <stdbool.h>
#include <stdint.h>

#define ROBOTVASF_SPI_VERSION 2
#define ROBOTVASF_CAP_ENVIRONMENT 1
#define ROBOTVASF_CAP_INFRARED 2
#define ROBOTVASF_CAP_STEPPER 4
#define ROBOTVASF_CAP_SERVO 8

typedef struct {
    uint8_t type, first, last, capabilities, infrared_channels;
} robotvasf_module_definition;

bool robotvasf_module_for_address(uint8_t address, robotvasf_module_definition *out);
