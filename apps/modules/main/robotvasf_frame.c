#include "robotvasf_frame.h"
#include <string.h>

uint8_t robotvasf_crc8(const uint8_t *data, size_t length)
{
    uint8_t crc = 0;
    for (size_t i = 0; i < length; ++i) {
        crc ^= data[i];
        for (int bit = 0; bit < 8; ++bit)
            crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1);
    }
    return crc;
}

bool robotvasf_frame_valid(const uint8_t frame[ROBOTVASF_FRAME_SIZE])
{
    return frame[2] <= ROBOTVASF_MAX_DATA &&
           robotvasf_crc8(frame, 3 + frame[2]) == frame[3 + frame[2]];
}

void robotvasf_frame_encode(uint8_t out[ROBOTVASF_FRAME_SIZE], uint8_t address,
                           uint8_t function, const void *data, uint8_t size)
{
    memset(out, 0, ROBOTVASF_FRAME_SIZE);
    if (size > ROBOTVASF_MAX_DATA) return;
    out[0] = address;
    out[1] = function;
    out[2] = size;
    if (size) memcpy(out + 3, data, size);
    out[3 + size] = robotvasf_crc8(out, 3 + size);
}
