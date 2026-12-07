#pragma once
#include "frame.h"

#define ROBOTVASF_SPI_GAP_US 1000
#define ROBOTVASF_SPI_PREPARE_US 2000
#define ROBOTVASF_SPI_REPLY_LIFETIME_US 50000

typedef struct {
    uint8_t frame[ROBOTVASF_FRAME_SIZE];
    uint8_t length;
    uint32_t epoch;
    int64_t completed_us;
} robotvasf_spi_request;

typedef struct {
    uint8_t rx[ROBOTVASF_FRAME_SIZE], tx[ROBOTVASF_FRAME_SIZE], addresses[32];
    unsigned rx_bits, tx_bits, tx_length;
    bool ignoring, tx_active, output_level, release_on_fall;
    volatile bool output_enabled;
    uint32_t epoch;
    int64_t last_rise_us, completed_us;
    volatile int64_t reply_until_us;
} robotvasf_spi_state;

bool robotvasf_spi_clock(robotvasf_spi_state *state, bool rising, bool mosi,
                        int64_t now, robotvasf_spi_request *request);
bool robotvasf_spi_current(const robotvasf_spi_state *state, const robotvasf_spi_request *request, int64_t now);
bool robotvasf_spi_prepare(robotvasf_spi_state *state, const robotvasf_spi_request *request,
                          const uint8_t *frame, uint8_t length, int64_t now);
void robotvasf_spi_expire(robotvasf_spi_state *state, int64_t now);

void robotvasf_spi_addresses(robotvasf_spi_state *state, const uint8_t *addresses, size_t count);
