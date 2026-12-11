"""Scenario-wide fictional exchange minimum and observable purchasing-power shock."""
def prepare(raw,turns):
    if type(raw) is not list:raise ValueError('price_shocks must be a list')
    seen=set();out=[]
    for x in raw:
        if (type(x) is not dict or set(x)!={'turn','min_price'} or type(x['turn']) is not int or
            type(x['min_price']) is not int or not 1<=x['turn']<=turns or not 2<=x['min_price']<=8
            or x['turn'] in seen):raise ValueError('Price shock turns must be distinct; minimum nominal price 2–8')
        seen.add(x['turn']);out.append(dict(x))
    return sorted(out,key=lambda v:v['turn'])

def floor(shocks,turn):
    return max([1]+[s['min_price']-(turn-s['turn']) for s in shocks if s['turn']<=turn])
