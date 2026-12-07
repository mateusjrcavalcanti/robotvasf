#pragma once
#include "spi_state.h"
void robotvasf_spi_init(const uint8_t *addresses, size_t count);
bool robotvasf_spi_receive(robotvasf_spi_request *request);
bool robotvasf_spi_request_current(const robotvasf_spi_request *request);
bool robotvasf_spi_reply(const robotvasf_spi_request *request, const uint8_t *frame, uint8_t length);
