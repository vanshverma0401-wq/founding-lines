"""Opt-in audience tags for engine events: scenario field "event_privacy": 1.

What the models see does not change. A seat's observation is built from world
state only (engine.observe), and its prompt is rendered from that observation
(engine.prompt); a round's event list is never an input to either. Each
module's observation already limits itself to the seat's own records, the two
parties of a two-town record, or what the seat can see on known map tiles and
in the public market book.

What changes is the replay record. With the field on, an event that reports one
town's own business, or a record kept by two towns, carries the "private_to"
audience that the observations already enforce, so that seat views of a replay
(the viewer's model perspective, mind_report shock windows, the spectator
export) can filter the same way. Nothing is removed and nothing else changes:
researchers keep every event, with its full content, in the replay and in the
world-observer view, and the game resolves identically.

The PUBLIC, PAIR, BASIN and SELF sets below define each event classification.
"""
VERSION = 1
SEATS = ('a', 'b', 'c', 'd')

# Left untagged: a town can learn these from the shared world. Map changes on
# tiles it knows (ownership, fields, units, settlement projects and
# development, roads, ports, groves, recovery sites), the public market book,
# and scenario notices with no acting seat. Any event with no acting seat stays
# untagged whatever its kind.
PUBLIC = frozenset({
    'expanded', 'contested', 'contest_defended',
    'field_planted', 'field_tended', 'field_harvested',
    'group_recruited', 'group_trained', 'group_moved', 'group_guarding', 'group_disbanded',
    'project_completed', 'colony_founded',
    'road_completed', 'road_worn',
    'port_opened', 'port_closed', 'port_reopened',
    'habitat_changed', 'watershed_restored',
    'civic_administration_suspended', 'civic_services_reopened', 'civilian_delegation_relocated',
    'market_posted',
    'route_disruption', 'freight_disruption', 'price_level_changed', 'credit_freeze', 'grove_stock_regrew',
})

# Records kept by exactly two towns: the acting seat and the counterpart the
# event names in target_seat. Both towns' observations show the record; no
# other town's does.
PAIR = frozenset({
    'offer_posted', 'offer_expired', 'trade_cleared', 'treaty_signed', 'peace', 'ceasefire',
    'cargo_dispatched', 'cargo_progress', 'cargo_delivered', 'cargo_failed',
    'market_filled', 'recovery_pact_confirmed', 'recovery_pact_ratified',
})

# Basin records: seen by the basin's upstream and downstream towns.
BASIN = frozenset({'water_rights_changed'})

# One town's own business: its stocks, people, institutions, orders, refusals
# and work in progress. Tagged with the acting seat only, even when the event
# names another town (a lost claim names the winner, who is not told).
SELF = frozenset({
    # base engine and map work
    'production', 'meals', 'overflow', 'spoilage', 'scouted', 'claim_lost', 'claim_tied',
    'order_deferred', 'project_deferred', 'field_deferred', 'group_deferred', 'water_draw_deferred',
    'group_upkeep',
    # society: households, meals, studies
    'household_meals', 'household_arrival', 'household_departure', 'household_workforce',
    'household_reserve_release', 'distribution_policy', 'society_deferred',
    'study_started', 'study_worked', 'study_completed',
    # generations: residents, schooling, era
    'resident_aged', 'resident_arrived', 'resident_departed', 'resident_relocated',
    'occupation_enrolled', 'occupation_learned', 'occupation_completed', 'occupation_cancelled',
    'education_deferred', 'era_advanced',
    # institutions: the local council
    'council_funded', 'council_proposed', 'council_vote', 'council_withdrawn', 'council_expired',
    'council_program_delivered',
    # jurisdiction: delegates, titles, appeals, compacts
    'municipal_election', 'delegate_nominated', 'title_registered', 'title_appealed',
    'appeal_transferred', 'title_appeal_upheld', 'title_appeal_denied', 'title_appeal_dismissed',
    'title_jurisdiction_ended', 'municipal_compact_signed', 'municipal_compact_ended',
    # colonies and development
    'colony_queued', 'colony_worked', 'colony_provisioned', 'colony_cancelled', 'colony_deferred',
    'colony_population_adjusted',
    'development_queued', 'development_worked', 'development_completed', 'development_serviced',
    'development_interrupted', 'development_cancelled', 'development_deferred',
    # resources, habitat, ecology
    'forest_stock_drawn', 'grove_restoration_started', 'habitat_order_committed',
    'sanitation_built', 'soil_restored', 'public_service_strain', 'watershed_harvest', 'ecology_deferred',
    # civic works and reserves
    'public_contribution', 'reserve_policy', 'reserve_served',
    'road_queued', 'road_progress', 'road_canceled', 'road_maintained',
    # transport work
    'port_queued', 'port_worked', 'port_cancelled', 'transport_deferred',
    # market, workshops, services, finance, revenue
    'goods_crafted', 'market_canceled', 'market_expired',
    'workshop_installed', 'workshop_on', 'workshop_off',
    'service_installed', 'service_on', 'service_off', 'service_setting', 'service_paid', 'service_fault',
    'service_repaired', 'mill_produced', 'joinery_produced', 'infrastructure_deferred',
    'credit_funded', 'public_dues', 'revenue_policy_set', 'revenue_policy_active',
    # recovery work and local network services
    'civic_recovery_funded', 'civilian_delegation_assigned',
    'network_service_chartered', 'network_service_maintained', 'network_service_lapsed',
})


def prepare(value):
    if type(value) is not int or value != VERSION:
        raise ValueError('Use event_privacy version 1')
    return VERSION


def audience(e, before):
    """The seats whose observations show the record this event reports."""
    kind, seat = e['kind'], e['seat']
    if kind in BASIN:
        b = before['ecology']['basins'][e['basin']]
        return sorted((b['upstream'], b['downstream']))
    if kind in PAIR and e.get('target_seat') in SEATS:
        return sorted({seat, e['target_seat']})
    return [seat]


def tag(events, before):
    """Add private_to to events that have no audience yet; an existing audience is never changed.

    `before` is the world state at the start of the round. Only the event dicts
    change; world state is read, never written.
    """
    for e in events:
        if (e.get('seat') not in SEATS or e['kind'] in PUBLIC
                or 'private_to' in e or e.get('privacy') == 'participants'):
            continue
        e['private_to'] = audience(e, before)
    return events
