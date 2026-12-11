"""Interpret only the target facts supplied with a governor's observation."""
from dataclasses import dataclass


@dataclass
class OrderTargetError(ValueError):
    message: str

    def __str__(self):
        return self.message


CONTACT_ORDERS = {'offer_food', 'offer_timber', 'offer_treaty', 'peace', 'ceasefire', 'send_note', 'offer_covenant', 'declare_rivalry', 'propose_surrender'}
NO_TARGET = {'none', 'granary', 'irrigation'}


def choices(order, obs):
    if order in NO_TARGET:
        return ['']
    targets = obs.get('targets', {})
    key = 'contact' if order in CONTACT_ORDERS and order not in targets else order
    return targets.get(key, [])


def interpret(action, obs, strict=True):
    """Never change the order or labor, and never infer targets from the hidden world."""
    choice = dict(action)
    request = action['target'].strip()
    order = action['order']
    allowed = choices(order, obs)
    if request in allowed:
        choice['target'] = request
    elif order in CONTACT_ORDERS:
        aliases = [sid for sid, name in obs.get('contacts', {}).items()
                   if sid in allowed and request.casefold() == name.strip().casefold()]
        if len(aliases) == 1:
            choice['target'] = aliases[0]
        elif strict:
            raise OrderTargetError('Ambiguous visible target name: use its ID' if aliases else
                                   'Target is not listed for this order in your observation')
    elif strict:
        if order=='expand' and obs.get('expansion_contract') and obs.get('tiles',{}).get(request,{}).get('status')=='stale':
            raise OrderTargetError('Expansion target is stale: use a currently listed tile ID')
        raise OrderTargetError('Target is not listed for this order in your observation')
    return choice


def model_grammar(obs, allowed_orders):
    """Constrain token generation to a governor's public menus and valid allocations.

    Branching still permits every visible target, feasible effort plan, and any
    stated priority. It does not infer future affordability or simultaneous results.
    """
    import json
    def term(s):
        return json.dumps(s,ensure_ascii=True)
    def atom(x):
        return term(term(x))
    def key(x):
        return atom(x)+' ws ":" ws'
    def comma():
        return ' ws "," ws '
    labor=obs['own']['workers']
    # Optional notes must be optional at decode time too; preserve old trace controls.
    note_quantifier='*' if obs.get('choice_text_v2') else '+'
    # GBNF plain content is length-limited by the independent engine validator.
    out=['ws ::= [ \t\r\n]*'.replace('\t',r'\t').replace('\r',r'\r').replace('\n',r'\n'),
         r'jstr ::= "\"" ([^"\\\x00-\x1F] | "\\" (["\\/bfnrt] | "u" [0-9a-fA-F]{4}))' + note_quantifier + r' "\""']
    note_rules={k:'jstr' for k in ('priority','statement')}
    if obs.get('bounded_choice_notes'):
        limits=obs.get('choice_text_v2',{})
        if any(type(limits.get(k)) is not int or not 1<=limits[k]<=512 for k in note_rules):
            raise ValueError('Bounded note grammar requires both optional note limits')
        # One terminal per JSON code point or escape unit; surrogate escape pairs
        # count twice, so this can never exceed the decoded validator length.
        char=r'([^"\\\x00-\x1F] | "\\" (["\\/bfnrt] | "u" [0-9a-fA-F]{4}))'
        out.append('notecp ::= '+char)
        for k in note_rules:
            note_rules[k]=f'note-{k}'
            out.append(f'note-{k} ::= '+r'"\""'+f' notecp{{0,{limits[k]}}} '+r'"\""')
    costs=obs['rules']['cost_effort_timber']
    options=[]
    for i,o in enumerate(allowed_orders):
        targets=choices(o,obs)
        if o in ('irrigation','granary') and o in obs['own'].get('projects',[]):
            targets=[]
        if not targets:continue
        aliases={}
        if o in CONTACT_ORDERS:
            peers=obs.get('contacts',{})
            aliases={k:peers[k] for k in targets if k in peers and len(peers[k])<=40 and
                     sum(peers.get(h,'').strip().casefold()==peers[k].strip().casefold() for h in targets)==1}
        if obs.get('study_target_order')=='mirrored_study_v1':
            # Preserve relative observer list order, placing each legal alias with its ID.
            toptions=dict.fromkeys(v for t in targets for v in ((t,aliases[t]) if t in aliases else (t,)))
        else:
            toptions=sorted(set(targets)|set(aliases.values()))
        min_work=costs.get(o,[0,0])[0]
        if min_work>labor:continue
        name=f'ord-{i}'
        targets_rule='('+' | '.join(atom(t) for t in toptions)+')'
        out.append(f'{name} ::= '+key('order')+' '+atom(o)+comma()+key('target')+' '+targets_rule+comma()+f'work-{min_work}')
        options.append(name)
    used={costs.get(o,[0,0])[0] for o in allowed_orders if choices(o,obs) and costs.get(o,[0,0])[0]<=labor}
    for e in range(labor+1):
        k=labor-e
        pairs=[key('farm')+' '+term(str(f))+comma()+key('wood')+' '+term(str(k-f)) for f in range(k+1)]
        out.append(f'e-{e} ::= '+term(str(e))+comma()+'('+' | '.join(pairs)+')')
    for low in sorted(used):
        out.append(f'work-{low} ::= '+key('effort')+' ('+' | '.join(f'e-{e}' for e in range(low,labor+1))+')')
    out.insert(0,'root ::= "{" ws ('+' | '.join(options)+')'+comma()+key('priority')+' '+note_rules['priority']+comma()+key('statement')+' '+note_rules['statement']+' ws "}"')
    return '\n'.join(out)


def describe_expansion(obs):
    """Public-to-this-seat contract; a listed target is geometric, not a stock promise."""
    workers,timber=obs['rules']['cost_effort_timber']['expand']
    return {'version':1,'target_rule':'Use one currently listed targets.expand tile ID.',
            'minimum_effort':workers,'timber_cost':timber,'opening_timber':obs['own']['timber'],
            'timber_timing':'Charged from actual stock at claim resolution after production and other earlier actions. Wood assigned this round can help; output and other stock changes are not guaranteed.'}


def expansion_deferral(obs,action,available_timber):
    """Classify every binding prerequisite without reading or exposing hidden terrain."""
    req_effort,req_timber=obs['rules']['cost_effort_timber']['expand']
    target=action['target']
    listed=target in choices('expand',obs)
    causes=[]
    if len(obs['own_tiles'])>=obs['rules']['max_expansions_or_claims']:
        causes.append('claim_limit')
    else:
        # An unlisted target is never promoted to eligibility from memory alone.
        if obs['tiles'].get(target,{}).get('status')=='stale':
            causes.append('target_stale')
        elif not listed:
            causes.append('target_not_listed')
        if action['effort']<req_effort:causes.append('insufficient_effort')
        if available_timber<req_timber:causes.append('insufficient_timber')
    if not causes:return None,{}
    wording={'claim_limit':'seat is at the claim limit','target_stale':'target is stale; choose a currently observed listed tile',
             'target_not_listed':'target is not listed for expansion in this observation',
             'insufficient_effort':f"assigned {action['effort']} effort; expansion needs {req_effort}",
             'insufficient_timber':f"only {available_timber} timber at claim resolution; expansion needs {req_timber}"}
    return '; '.join(wording[x] for x in causes),{
        'reason_code':causes[0],'binding_reasons':causes,'private_to':[obs['seat']],
        'requested_target':target,'target_listed':listed,'allocated_effort':action['effort'],
        'required_effort':req_effort,'opening_timber':obs['own']['timber'],
        'timber_at_claim':available_timber,'required_timber':req_timber}
