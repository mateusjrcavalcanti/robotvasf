#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define ROBOTVASF_FRAME_HEADER 12
#define ROBOTVASF_MAX_DATA 28
#define ROBOTVASF_FRAME_SIZE (ROBOTVASF_FRAME_HEADER + ROBOTVASF_MAX_DATA + 2)
#define ROBOTVASF_WIRE_VERSION 4
#define ROBOTVASF_REQUEST_MAGIC 0xa5
#define ROBOTVASF_RESPONSE_MAGIC 0x5a

uint16_t robotvasf_crc16(const uint8_t *data, size_t length);
size_t robotvasf_frame_length(const uint8_t *frame);
bool robotvasf_frame_valid(const uint8_t *frame, size_t length, bool response);
size_t robotvasf_frame_encode(uint8_t out[ROBOTVASF_FRAME_SIZE], uint8_t address,
    uint8_t function, uint32_t session, uint16_t sequence, const void *data, uint8_t size, bool response);
