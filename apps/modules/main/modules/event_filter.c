#include "event_filter.h"
#include <math.h>
#include <string.h>
static void put32(uint8_t *p, uint32_t n) { for(int i=0;i<4;i++) p[i]=n>>(24-i*8); }
bool rv_configure(rv_events *s, uint8_t id, const rv_rule *r) {
    if(id<1 || id>RV_SUBSCRIPTIONS) return false;
    rv_event keep[RV_EVENTS]; uint8_t count=0;
    for(uint8_t i=0;i<s->count;i++) { rv_event e=s->queue[(s->head+i)%RV_EVENTS]; if(e.subscription!=id) keep[count++]=e; }
    memcpy(s->queue,keep,count*sizeof(rv_event)); s->head=0; s->count=count;
    rv_filter *f=&s->filters[id-1]; memset(f,0,sizeof(*f));
    if(!r) {
        bool any=false; for(int i=0;i<RV_SUBSCRIPTIONS;i++) any|=s->filters[i].active;
        if(!any) { s->head=0; s->count=0; s->overflow=false; }
        return true;
    }
    if(r->compare>5 || r->edge>2 || !isfinite(r->threshold) || !isfinite(r->hysteresis) ||
       r->hysteresis<0 || (r->compare==0 && r->threshold<0) || r->interval_ms<1 || r->interval_ms>60000) return false;
    f->rule=*r; f->active=true; return true;
}
bool rv_sample(rv_filter *f, float v, uint32_t now) {
    if(!f->active || (f->quality_initialized && (int32_t)(now-f->next)<0)) return false;
    rv_rule *r=&f->rule; f->next=now+r->interval_ms;
    bool valid=isfinite(v), quality_change=f->quality_initialized && valid!=f->valid;
    bool first=!f->quality_initialized; f->quality_initialized=true; f->valid=valid;
    if(!valid) return quality_change || (first && (r->flags&1));
    if(quality_change) { f->initialized=false; f->candidate=false; }
    bool initial=!f->initialized, state=false;
    if(r->compare==0) {
        if(initial) { f->initialized=true; f->previous=v; return r->flags&1; }
        bool changed=r->threshold==0 ? v!=f->previous : fabsf(v-f->previous)>=r->threshold;
        if(!changed) { f->since=now; f->candidate=false; return false; }
        if(!f->candidate) { f->candidate=true; f->since=now; }
        if((uint32_t)(now-f->since)<r->stable_ms) return false;
        f->candidate=false; f->previous=v; return true;
    }
    float t=r->threshold;
    if(r->compare==1 || r->compare==2) { if(f->state) t-=r->hysteresis; state=r->compare==1 ? v>t:v>=t; }
    else if(r->compare==3 || r->compare==4) { if(f->state) t+=r->hysteresis; state=r->compare==3 ? v<t:v<=t; }
    else state=v!=0;
    if(initial) { f->initialized=true; f->state=state; f->candidate=state; f->since=now; return (r->flags&1) && (r->edge==0 || (r->edge==1)==state); }
    if(state==f->state) { f->candidate=state; f->since=now; return false; }
    if(state!=f->candidate) { f->candidate=state; f->since=now; }
    if((uint32_t)(now-f->since)<r->stable_ms) return false;
    f->state=state; return r->edge==0 || (r->edge==1)==state;
}
void rv_enqueue(rv_events *s, uint8_t id, const uint8_t *data, uint8_t length, uint32_t now) {
    if(length>17) return;
    if(s->count==RV_EVENTS) { s->overflow=true; return; }
    rv_event *e=&s->queue[(s->head+s->count)%RV_EVENTS];
    s->sequence=s->sequence%65535+1; e->sequence=s->sequence; e->subscription=id;
    e->captured_ms=now; e->length=length; memcpy(e->data,data,length); s->count++;
}
uint8_t rv_fetch(rv_events *s, uint16_t ack, uint8_t *out) {
    if(s->count && ack==s->queue[s->head].sequence) { s->head=(s->head+1)%RV_EVENTS; s->count--; }
    if(!s->count) { out[0]=s->overflow?2:0; for(int i=0;i<RV_SUBSCRIPTIONS;i++) if(s->filters[i].active) out[0]|=1; return 1; }
    rv_event *e=&s->queue[s->head]; out[0]=e->sequence>>8; out[1]=e->sequence;
    out[2]=e->subscription | (s->overflow?128:0); put32(out+3,s->boot); put32(out+7,e->captured_ms);
    memcpy(out+11,e->data,e->length); return 11+e->length;
}
