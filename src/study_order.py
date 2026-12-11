"""Study-only relative target presentation in every decision window. No legal option is added or removed."""
import re

MODE='mirrored_study_v1'
TILE=re.compile(r't-(\d{2,4})-(\d{2,4})')
LOCAL_ID=re.compile(r'^(home|council|spring|practice)-([abcd])(?=-|$)')
COHORT=re.compile(r'^([abcd])-(hearth|river)$')
BY_ACTOR=re.compile(r'^(group|scout)-([abcd])-([0-9]+)$')
BY_ROUND=re.compile(r'^(offer|freight|terms|loan|covenant)-([0-9]+)-([abcd])$')
UNORDERED={'invite_federation','build_road','work_road','cancel_road','maintain_road'}


def relative_order(obs,width,height):
    s=obs['seat']; flip_x=s in ('b','d'); flip_y=s in ('c','d')
    seats={k:'abcd'[i^int(flip_x)^(2*int(flip_y))] for i,k in enumerate('abcd')}
    def coordinate(m):
        x,y=map(int,m.groups())
        if not (0<=x<width and 0<=y<height):return m[0]
        return f't-{(width-1-x if flip_x else x):02d}-{(height-1-y if flip_y else y):02d}'
    def atom(v):
        if v in seats:return seats[v]
        if re.fullmatch(r'basin-[abcd]{2}',v):return 'basin-'+''.join(sorted(seats[k] for k in v[-2:]))
        cohort=COHORT.match(v)
        if cohort:return seats[cohort[1]]+'-'+cohort[2]
        actor=BY_ACTOR.match(v)
        if actor:return '-'.join((actor[1],seats[actor[2]],actor[3]))
        dated=BY_ROUND.match(v)
        if dated:return '-'.join((dated[1],dated[2],seats[dated[3]]))
        return TILE.sub(coordinate,LOCAL_ID.sub(lambda m:m[1]+'-'+seats[m[2]],v))
    for order,targets in obs['targets'].items():
        def key(t):
            parts=[atom(k) for k in t.split('@')]
            return tuple(sorted(parts) if order in UNORDERED else parts)
        obs['targets'][order]=sorted(targets,key=key)
    obs['study_target_order']=MODE
    return obs
