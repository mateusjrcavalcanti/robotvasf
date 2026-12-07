#include "replay.h"
#include <string.h>
int robotvasf_replay_lookup(const robotvasf_replay *entry, const uint8_t *request, uint8_t length)
{
    if (!entry->request_length || memcmp(entry->request + 5, request + 5, 6)) return 0;
    return entry->request_length == length && !memcmp(entry->request, request, length) ? 1 : -1;
}
void robotvasf_replay_store(robotvasf_replay *entry, const uint8_t *request, uint8_t request_length,
                           const uint8_t *reply, uint8_t reply_length)
{
    memcpy(entry->request, request, request_length); memcpy(entry->reply, reply, reply_length);
    entry->request_length = request_length; entry->reply_length = reply_length;
}
