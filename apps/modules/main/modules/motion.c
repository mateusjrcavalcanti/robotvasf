#include "motion.h"
#include <limits.h>
#include <stdlib.h>
static const uint8_t phases[]={1,3,2,6,4,12,8,9};
void rv_motion_stop(rv_motion *m, uint8_t reason) { m->reason=reason; m->energized=false; m->remaining=0; }
bool rv_motion_start(rv_motion *m, uint8_t mode, int32_t value, uint32_t duration, uint16_t speed,
                     uint16_t acceleration, uint16_t lease, uint32_t owner, uint32_t now) {
    if(m->reason==1 || mode>2 || !owner || speed<1 || speed>1000 || acceleration>10000 || lease<200 || lease>5000 ||
       (mode==0 && (value<-100000 || value>100000 || (int64_t)m->position+value>INT32_MAX || (int64_t)m->position+value<INT32_MIN)) ||
       (mode!=0 && value!=1 && value!=-1) || (mode==1 && (!duration || duration>1800000))) return false;
    m->command=m->command%65535+1; m->owner=owner; m->mode=mode; m->direction=value<0?-1:1;
    m->remaining=mode==0?abs(value):0; m->speed=speed; m->acceleration=acceleration;
    m->ramp_remainder=0; m->current_speed=acceleration && speed>50?50:speed; m->interval=1000000/m->current_speed;
    m->deadline=now+(uint32_t)lease*1000; m->until=now+duration*1000;
    m->next=now+m->interval; m->reason=mode==0 && !value?2:1; m->energized=false; return true;
}
bool rv_motion_renew(rv_motion *m, uint32_t owner, uint16_t command, uint16_t lease, uint32_t now) {
    if(m->reason!=1 || m->owner!=owner || m->command!=command || lease<200 || lease>5000 || (int32_t)(now-m->deadline)>=0) return false;
    m->deadline=now+(uint32_t)lease*1000; return true;
}
uint8_t rv_motion_tick(rv_motion *m, uint32_t now) {
    if(m->reason!=1) return 0;
    if((int32_t)(now-m->deadline)>=0) { rv_motion_stop(m,4); return 0; }
    if(m->mode==1 && (int32_t)(now-m->until)>=0) { rv_motion_stop(m,2); return 0; }
    if((int32_t)(now-m->next)<0) return m->energized?phases[m->phase]:0;
    if(m->mode==0 && !m->remaining) { rv_motion_stop(m,2); return 0; }
    if((m->position==INT32_MAX && m->direction>0) || (m->position==INT32_MIN && m->direction<0)) { rv_motion_stop(m,3); return 0; }
    m->position+=m->direction; m->phase=(m->phase+m->direction+8)%8; m->energized=true;
    if(m->mode==0) --m->remaining;
    if(m->acceleration && m->current_speed<m->speed) {
        m->ramp_remainder+=m->acceleration*m->interval;
        uint32_t increase=m->ramp_remainder/1000000; m->ramp_remainder%=1000000;
        m->current_speed+=increase; if(m->current_speed>m->speed) m->current_speed=m->speed;
        m->interval=1000000/m->current_speed;
    }
    m->next+=m->interval;
    if((int32_t)(now-m->next)>=0) m->next=now+m->interval;
    return phases[m->phase];
}
