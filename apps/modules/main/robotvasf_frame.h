#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define ROBOTVASF_FRAME_SIZE 32
#define ROBOTVASF_MAX_DATA 28

uint8_t robotvasf_crc8(const uint8_t *data, size_t length);
bool robotvasf_frame_valid(const uint8_t frame[ROBOTVASF_FRAME_SIZE]);
void robotvasf_frame_encode(uint8_t out[ROBOTVASF_FRAME_SIZE], uint8_t address,
                           uint8_t function, const void *data, uint8_t size);
