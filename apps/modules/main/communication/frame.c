#include "frame.h"
#include <string.h>

uint16_t robotvasf_crc16(const uint8_t *data, size_t length)
{
    uint16_t crc = 0xffff;
    for (size_t i = 0; i < length; ++i) {
        crc ^= (uint16_t)data[i] << 8;
        for (int bit = 0; bit < 8; ++bit)
            crc = crc & 0x8000 ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
    return crc;
}

size_t robotvasf_frame_length(const uint8_t *frame)
{
    return frame[11] <= ROBOTVASF_MAX_DATA ? ROBOTVASF_FRAME_HEADER + frame[11] + 2 : 0;
}

bool robotvasf_frame_valid(const uint8_t *frame, size_t length, bool response)
{
    if (length < ROBOTVASF_FRAME_HEADER + 2 || length > ROBOTVASF_FRAME_SIZE ||
        frame[0] != (response ? ROBOTVASF_RESPONSE_MAGIC : ROBOTVASF_REQUEST_MAGIC) ||
        frame[1] != (response ? ROBOTVASF_REQUEST_MAGIC : ROBOTVASF_RESPONSE_MAGIC) ||
        frame[2] != ROBOTVASF_WIRE_VERSION || !frame[3] ||
        !(frame[5] | frame[6]) || robotvasf_frame_length(frame) != length) return false;
    return robotvasf_crc16(frame, length - 2) == ((uint16_t)frame[length - 2] << 8 | frame[length - 1]);
}

size_t robotvasf_frame_encode(uint8_t out[ROBOTVASF_FRAME_SIZE], uint8_t address,
    uint8_t function, uint32_t session, uint16_t sequence, const void *data, uint8_t size, bool response)
{
    if (!address || !sequence || size > ROBOTVASF_MAX_DATA) return 0;
    memset(out, 0, ROBOTVASF_FRAME_SIZE);
    out[0] = response ? ROBOTVASF_RESPONSE_MAGIC : ROBOTVASF_REQUEST_MAGIC;
    out[1] = response ? ROBOTVASF_REQUEST_MAGIC : ROBOTVASF_RESPONSE_MAGIC;
    out[2] = ROBOTVASF_WIRE_VERSION; out[3] = address; out[4] = function;
    out[5] = sequence >> 8; out[6] = sequence;
    for (int i = 0; i < 4; ++i) out[7 + i] = session >> (24 - i * 8);
    out[11] = size;
    if (size) memcpy(out + ROBOTVASF_FRAME_HEADER, data, size);
    size_t length = ROBOTVASF_FRAME_HEADER + size + 2;
    uint16_t crc = robotvasf_crc16(out, length - 2);
    out[length - 2] = crc >> 8; out[length - 1] = crc;
    return length;
}
