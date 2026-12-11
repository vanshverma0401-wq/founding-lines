"""Scenario-selectable fictional calendar; objective-free and replay stable."""
from copy import deepcopy

SEASONS=('Spring','Summer','Autumn','Winter')

def prepare(raw):
    if type(raw) is not dict or set(raw)!={'schema_version','rounds_per_season'}:
        raise ValueError('Calendar profile requires schema_version and rounds_per_season')
    v=raw['schema_version']; period=raw['rounds_per_season']
    if type(v) is not int or v!=1 or type(period) is not int or not 1<=period<=4:
        raise ValueError('Calendar profile v1 accepts 1–4 decisions per season')
    return deepcopy(raw)

def phase(i,profile=None):
    pace=(profile or {}).get('rounds_per_season',1)
    s=i//pace
    return {'round':i+1,'year':s//4+1,'season':SEASONS[s%4],'subround':i%pace+1,
            'rounds_per_season':pace,'season_index':s%4}

def display(i,profile=None):
    when=phase(i,profile)
    suffix=f" · Step {when['subround']}/{when['rounds_per_season']}" if when['rounds_per_season']>1 else ""
    return f"{when['season']} · Year {when['year']}{suffix}"
