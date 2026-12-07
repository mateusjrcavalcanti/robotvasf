#include "spi_state.h"
#include <string.h>
#ifdef ESP_PLATFORM
#include "esp_attr.h"
#else
#define IRAM_ATTR
#endif

void robotvasf_spi_addresses(robotvasf_spi_state *s, const uint8_t *addresses, size_t count)
{
    memset(s->addresses, 0, sizeof s->addresses);
    for (size_t i = 0; i < count; ++i)
        if (addresses[i]) s->addresses[addresses[i] >> 3] |= 1U << (addresses[i] & 7);
}

static void IRAM_ATTR release(robotvasf_spi_state *s)
{
    s->tx_active = s->output_enabled = s->release_on_fall = false;
}

void IRAM_ATTR robotvasf_spi_expire(robotvasf_spi_state *s, int64_t now)
{
    if (s->output_enabled && now > s->reply_until_us) release(s);
}

bool IRAM_ATTR robotvasf_spi_clock(robotvasf_spi_state *s, bool rising, bool mosi,
                                  int64_t now, robotvasf_spi_request *request)
{
    robotvasf_spi_expire(s, now);
    if (!rising) {
        if (s->release_on_fall) release(s);
        else if (s->tx_active)
            s->output_level = (s->tx[s->tx_bits / 8] >> (7 - s->tx_bits % 8)) & 1;
        return false;
    }
    if (!s->last_rise_us || now - s->last_rise_us >= ROBOTVASF_SPI_GAP_US) {
        s->rx_bits = 0;
        s->ignoring = false;
        memset(s->rx, 0, sizeof s->rx);
    }
    s->last_rise_us = now;
    if (s->tx_active && ++s->tx_bits == s->tx_length * 8) {
        s->tx_active = false;
        s->release_on_fall = true;
    }
    if (s->ignoring) return false;
    s->rx[s->rx_bits / 8] |= (uint8_t)mosi << (7 - s->rx_bits % 8);
    if (++s->rx_bits % 8) return false;
    unsigned bytes = s->rx_bits / 8;
    if (bytes == 1) {
        if (s->rx[0] != ROBOTVASF_REQUEST_MAGIC) { s->ignoring = true; return false; }
        // A new request revokes every old response, including on other boards.
        ++s->epoch;
        release(s);
    }
    if ((bytes == 2 && s->rx[1] != ROBOTVASF_RESPONSE_MAGIC) ||
        (bytes == 3 && s->rx[2] != ROBOTVASF_WIRE_VERSION)) {
        s->ignoring = true;
        return false;
    }
    if (bytes == 4 && !(s->addresses[s->rx[3] >> 3] & (1U << (s->rx[3] & 7)))) {
        s->ignoring = true;
        return false;
    }
    if (bytes < ROBOTVASF_FRAME_HEADER) return false;
    size_t length = ROBOTVASF_FRAME_HEADER + s->rx[11] + 2;
    if (s->rx[11] > ROBOTVASF_MAX_DATA) { s->ignoring = true; return false; }
    if (bytes < length) return false;
    memcpy(request->frame, s->rx, length);
    request->length = length; request->epoch = s->epoch;
    request->completed_us = s->completed_us = now;
    s->ignoring = true;
    return true;
}

bool robotvasf_spi_current(const robotvasf_spi_state *s, const robotvasf_spi_request *r, int64_t now)
{
    return r->epoch == s->epoch && now >= r->completed_us &&
        now - r->completed_us <= ROBOTVASF_SPI_PREPARE_US && s->last_rise_us == r->completed_us;
}

bool robotvasf_spi_prepare(robotvasf_spi_state *s, const robotvasf_spi_request *r,
                          const uint8_t *frame, uint8_t length, int64_t now)
{
    if (!robotvasf_spi_current(s, r, now) || length < ROBOTVASF_FRAME_HEADER + 2 || length > ROBOTVASF_FRAME_SIZE) return false;
    memcpy(s->tx, frame, length);
    s->tx_bits = 0; s->tx_length = length;
    s->output_level = frame[0] >> 7;
    s->release_on_fall = false;
    s->output_enabled = s->tx_active = true;
    s->reply_until_us = r->completed_us + ROBOTVASF_SPI_REPLY_LIFETIME_US;
    return true;
}
