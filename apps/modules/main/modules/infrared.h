#pragma once
#include <stdint.h>

void robotvasf_infrared_init(uint8_t channels);
uint8_t robotvasf_infrared_read(uint8_t channels);
