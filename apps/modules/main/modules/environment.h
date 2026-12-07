#pragma once
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float temperature, humidity, light;
    uint16_t sample_age, light_raw;
    bool dht_valid, light_valid;
} robotvasf_environment_reading;

void robotvasf_environment_init(void);
robotvasf_environment_reading robotvasf_environment_read(void);
