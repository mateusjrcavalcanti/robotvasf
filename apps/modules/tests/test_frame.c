#include <assert.h>
#include <string.h>
#include "frame.h"
#include "replay.h"

int main(void)
{
    uint8_t frame[ROBOTVASF_FRAME_SIZE], reply[ROBOTVASF_FRAME_SIZE];
    uint8_t payload[] = {0, 0, 0, 160};
    size_t length = robotvasf_frame_encode(frame, 16, 110, 0x12345678, 42, payload, 4, false);
    assert(length == 18 && robotvasf_frame_valid(frame, length, false));
    assert(frame[3] == 16 && frame[4] == 110 && frame[11] == 4);
    assert(!memcmp(frame + ROBOTVASF_FRAME_HEADER, payload, 4));
    assert(!robotvasf_frame_valid(frame, length, true));
    assert(!robotvasf_frame_valid(frame, length - 1, false));
    for (size_t byte = 0; byte < length; ++byte) {
        frame[byte] ^= 1;
        assert(!robotvasf_frame_valid(frame, length, false));
        frame[byte] ^= 1;
    }
    robotvasf_replay cache = {0};
    assert(robotvasf_replay_lookup(&cache, frame, length) == 0);
    uint8_t ack = 0;
    size_t reply_length = robotvasf_frame_encode(reply, 16, 110, 0x12345678, 42, &ack, 1, true);
    robotvasf_replay_store(&cache, frame, length, reply, reply_length);
    assert(robotvasf_replay_lookup(&cache, frame, length) == 1);
    frame[12] ^= 1;
    assert(robotvasf_replay_lookup(&cache, frame, length) == -1);
    frame[7] ^= 1;
    assert(robotvasf_replay_lookup(&cache, frame, length) == 0);
    assert(robotvasf_crc16((const uint8_t *)"123456789", 9) == 0x29b1);
    return 0;
}
