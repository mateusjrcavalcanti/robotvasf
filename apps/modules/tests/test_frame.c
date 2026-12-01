#include <assert.h>
#include <string.h>
#include "../main/robotvasf_frame.h"

int main(void)
{
    uint8_t frame[32];
    uint8_t payload[] = {0, 0, 0, 32};
    robotvasf_frame_encode(frame, 1, 110, payload, sizeof payload);
    assert(robotvasf_frame_valid(frame));
    assert(frame[0] == 1 && frame[1] == 110 && frame[2] == 4);
    assert(memcmp(frame + 3, payload, 4) == 0);
    frame[4] ^= 1;
    assert(!robotvasf_frame_valid(frame));
    robotvasf_frame_encode(frame, 2, 254, NULL, 0);
    assert(robotvasf_frame_valid(frame));
    assert(frame[3] == robotvasf_crc8(frame, 3));
    frame[2] = 29;
    assert(!robotvasf_frame_valid(frame));
    return 0;
}
