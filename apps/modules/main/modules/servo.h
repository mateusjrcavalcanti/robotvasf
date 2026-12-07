#pragma once
#include <stdint.h>

void robotvasf_servo_init(void);
uint8_t robotvasf_servo_position(void);
void robotvasf_servo_set_position(uint8_t angle);
