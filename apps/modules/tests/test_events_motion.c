#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "event_filter.h"
#include "motion.h"
int main(void) {
    rv_events events={.boot=123}; uint8_t data[17]={1},out[28];
    rv_rule rule={.sensor=2,.compare=0,.threshold=10,.interval_ms=1,.flags=1};
    assert(rv_configure(&events,1,&rule)); assert(rv_sample(&events.filters[0],20,1));
    assert(!rv_sample(&events.filters[0],25,2)); assert(rv_sample(&events.filters[0],30,3));
    rule.threshold=2; assert(rv_configure(&events,2,&rule)); assert(rv_sample(&events.filters[1],20,1));
    assert(rv_sample(&events.filters[1],23,2)); /* Independent baselines. */
    rule.compare=1; rule.threshold=10; rule.hysteresis=2; rule.stable_ms=3; rule.flags=0;
    assert(rv_configure(&events,3,&rule)); assert(!rv_sample(&events.filters[2],5,1));
    assert(!rv_sample(&events.filters[2],11,2)); assert(rv_sample(&events.filters[2],11,5));
    assert(!rv_sample(&events.filters[2],9,6)); assert(!rv_sample(&events.filters[2],7,7));
    assert(rv_sample(&events.filters[2],7,10));
    rv_enqueue(&events,1,data,17,7); assert(rv_fetch(&events,0,out)==28);
    uint16_t seq=(out[0]<<8)|out[1]; uint8_t copy[28]; memcpy(copy,out,28);
    assert(rv_fetch(&events,0,out)==28 && !memcmp(copy,out,28));
    assert(rv_fetch(&events,seq,out)==1 && out[0]==1);
    for(int i=0;i<17;i++) rv_enqueue(&events,1,data,1,8);
    assert(events.count==16 && events.overflow); assert(rv_fetch(&events,0,out)==12 && (out[2]&128));
    rv_motion motor={0};
    assert(rv_motion_start(&motor,0,8,0,250,0,1000,42,0)); uint16_t cmd=motor.command;
    for(int i=1;i<=8;i++) { assert(rv_motion_tick(&motor,i*4000)); assert(motor.position==i); }
    assert(rv_motion_tick(&motor,32250));
    assert(rv_motion_tick(&motor,36000)==0 && motor.reason==2 && !motor.energized);
    assert(!rv_motion_renew(&motor,42,cmd,1000,36000));
    assert(rv_motion_start(&motor,2,-1,0,100,0,200,42,40000));
    assert(!rv_motion_renew(&motor,43,motor.command,200,50000));
    assert(rv_motion_tick(&motor,50000)); assert(motor.position==7);
    assert(rv_motion_tick(&motor,240000)==0 && motor.reason==4);
    assert(!rv_motion_renew(&motor,42,motor.command,200,240000)); /* No resurrection. */
    assert(rv_motion_start(&motor,1,1,100,100,0,1000,42,250000));
    assert(rv_motion_tick(&motor,350000)==0 && motor.reason==2);
    assert(rv_motion_start(&motor,2,1,0,100,0,200,42,0xffff0000));
    assert(rv_motion_tick(&motor,0xffff3000)); assert(rv_motion_tick(&motor,0x00030000)==0 && motor.reason==4);
    puts("Event filters, queue/ACK, timer and leases: OK");
}
