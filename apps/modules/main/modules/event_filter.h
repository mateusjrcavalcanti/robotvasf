#pragma once
#include <stdbool.h>
#include <stdint.h>
#define RV_SUBSCRIPTIONS 8
#define RV_EVENTS 16
/* compare: 0 delta, 1 >, 2 >=, 3 <, 4 <=, 5 boolean; edge 0 both,1 rising,2 falling */
typedef struct { uint8_t sensor, compare, edge, flags; float threshold, hysteresis; uint16_t stable_ms; uint32_t interval_ms; } rv_rule;
typedef struct { rv_rule rule; bool active, initialized, state, candidate, quality_initialized, valid; float previous; uint32_t since, next; } rv_filter;
typedef struct { uint16_t sequence; uint8_t subscription; uint32_t captured_ms; uint8_t length, data[17]; } rv_event;
typedef struct { rv_filter filters[RV_SUBSCRIPTIONS]; rv_event queue[RV_EVENTS]; uint8_t head, count; uint16_t sequence; bool overflow; uint32_t boot; } rv_events;
bool rv_configure(rv_events *, uint8_t, const rv_rule *);
bool rv_sample(rv_filter *, float, uint32_t);
void rv_enqueue(rv_events *, uint8_t, const uint8_t *, uint8_t, uint32_t);
uint8_t rv_fetch(rv_events *, uint16_t, uint8_t *);
