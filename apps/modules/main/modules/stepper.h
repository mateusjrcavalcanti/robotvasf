#pragma once
#include "motion.h"
typedef struct { int32_t position; bool busy, energized; uint16_t command; uint8_t reason; } robotvasf_stepper_reading;
void robotvasf_stepper_init(void);
robotvasf_stepper_reading robotvasf_stepper_read(void);
bool robotvasf_stepper_start(uint8_t mode, int32_t value, uint32_t duration, uint16_t speed, uint16_t acceleration, uint16_t lease, uint32_t owner);
bool robotvasf_stepper_renew(uint32_t owner, uint16_t command, uint16_t lease);
void robotvasf_stepper_stop(void);
