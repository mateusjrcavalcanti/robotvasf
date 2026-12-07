#pragma once
#include <stdbool.h>
#include <stdint.h>
/* reasons idle=0, running=1, completed=2, stopped=3, lease expired=4 */
typedef struct { int32_t position, remaining; uint32_t owner, deadline, until, interval, next, speed, acceleration, current_speed, ramp_remainder; uint16_t command; uint8_t mode, reason, phase; int8_t direction; bool energized; } rv_motion;
bool rv_motion_start(rv_motion *, uint8_t, int32_t, uint32_t, uint16_t, uint16_t, uint16_t, uint32_t, uint32_t);
bool rv_motion_renew(rv_motion *, uint32_t, uint16_t, uint16_t, uint32_t);
void rv_motion_stop(rv_motion *, uint8_t);
uint8_t rv_motion_tick(rv_motion *, uint32_t);
