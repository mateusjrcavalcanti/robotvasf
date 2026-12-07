#pragma once
#include "frame.h"
typedef struct {
    uint8_t request[ROBOTVASF_FRAME_SIZE], reply[ROBOTVASF_FRAME_SIZE];
    uint8_t request_length, reply_length;
} robotvasf_replay;
/* 0=new request, 1=identical replay, -1=same transaction with different content. */
int robotvasf_replay_lookup(const robotvasf_replay *entry, const uint8_t *request, uint8_t length);
void robotvasf_replay_store(robotvasf_replay *entry, const uint8_t *request, uint8_t request_length,
                           const uint8_t *reply, uint8_t reply_length);
