#include <assert.h>
#include <string.h>
#include "frame.h"
#include "spi_state.h"

static int64_t now = 100;
static bool clock_byte(robotvasf_spi_state *state, uint8_t data, robotvasf_spi_request *request, uint8_t *read)
{
    bool complete = false;
    *read = 0;
    for (int bit = 7; bit >= 0; --bit) {
        // Sample MISO on the rising edge; only the falling edge changes it.
        *read = (*read << 1) | (state->output_enabled && state->output_level);
        complete |= robotvasf_spi_clock(state, true, (data >> bit) & 1, now, request);
        now += 50;
        robotvasf_spi_clock(state, false, false, now, request);
        now += 50;
    }
    return complete;
}
int main(void)
{
    robotvasf_spi_state target = {0}, other = {0};
    robotvasf_spi_request request = {0}, ignored = {0};
    uint8_t target_address = 8, other_address = 9;
    robotvasf_spi_addresses(&target, &target_address, 1);
    robotvasf_spi_addresses(&other, &other_address, 1);
    uint8_t frame[ROBOTVASF_FRAME_SIZE], response[ROBOTVASF_FRAME_SIZE], read = 0;
    size_t length = robotvasf_frame_encode(frame, 8, 100, 123, 1, NULL, 0, false);
    for (size_t i = 0; i < length; ++i) {
        bool ready = clock_byte(&target, frame[i], &request, &read);
        now -= 800;
        assert(!clock_byte(&other, frame[i], &ignored, &read));
        assert(ready == (i + 1 == length));
        assert(!target.output_enabled && !other.output_enabled);
    }
    // A partial header followed by an idle gap must not desynchronize the bus.
    now += 1500;
    for (size_t i = 0; i < 6; ++i) clock_byte(&target, frame[i], &ignored, &read);
    now += 1500;
    for (size_t i = 0; i < length; ++i) {
        bool ready = clock_byte(&target, frame[i], &request, &read);
        assert(ready == (i + 1 == length));
    }
    uint8_t presence = 1;
    size_t reply_length = robotvasf_frame_encode(response, 8, 100, 123, 1, &presence, 1, true);
    assert(robotvasf_spi_prepare(&target, &request, response, reply_length, now));
    assert(!robotvasf_spi_prepare(&other, &ignored, response, reply_length, now + ROBOTVASF_SPI_PREPARE_US + 1));
    now += 3000;
    uint8_t received[ROBOTVASF_FRAME_SIZE] = {0};
    for (size_t i = 0; i < reply_length; ++i) {
        clock_byte(&target, 0, &ignored, &received[i]);
        assert(!other.output_enabled);
    }
    assert(!memcmp(received, response, reply_length));
    assert(!target.output_enabled); // Last falling edge must release MISO.
    assert(!robotvasf_spi_prepare(&target, &request, response, reply_length, now));
    // A new request revokes a prepared response on every listening board.
    now += 1500;
    for (size_t i = 0; i < length; ++i) clock_byte(&target, frame[i], &request, &read);
    assert(robotvasf_spi_prepare(&target, &request, response, reply_length, now));
    now += 1500;
    clock_byte(&target, ROBOTVASF_REQUEST_MAGIC, &ignored, &read);
    assert(!target.output_enabled);
    assert(!robotvasf_spi_prepare(&target, &request, response, reply_length, now));
    // Missing master clocks cannot leave the bus driven indefinitely.
    now += 1500;
    for (size_t i = 0; i < length; ++i) clock_byte(&target, frame[i], &request, &read);
    assert(robotvasf_spi_prepare(&target, &request, response, reply_length, now));
    robotvasf_spi_expire(&target, now + ROBOTVASF_SPI_REPLY_LIFETIME_US + 1);
    assert(!target.output_enabled);
    return 0;
}
