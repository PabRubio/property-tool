"""Lacewing's five-theme screening rubric for both property types."""
from bisect import bisect_left
from decimal import Decimal, ROUND_HALF_UP

from .reports import gbp, pct


# The same cutoffs drive the model and the printed key. The first match wins.
LEVERAGE_LIMITS = (40, 60, 75, 85)
COVER_MINIMUMS = (1.75, 1.50, 1.25, 1.00)
RENT_LOSS_LIMITS = (2, 5, 10, 20)
UNPRICED_LIMITS = (0, 10, 25, 50)
EPC_BANDS = (('A','B'), ('C',), ('D',), ('E',), ('F','G'))
FLOOD_BANDS = ('Very low', 'Low', 'Medium', 'High', 'Very high')


def printed_bands():
    def upper_bounds(limits):
        return [('≤' if n else '')+f'{n}%' for n in limits]+[f'>{limits[-1]}%']
    return {
        'Leverage': upper_bounds(LEVERAGE_LIMITS),
        'Borrowing': [f'≥{n:.2f}' for n in COVER_MINIMUMS]+[f'<{COVER_MINIMUMS[-1]:.2f}'],
        'Letting and occupancy': upper_bounds(RENT_LOSS_LIMITS),
        'Management and budget': upper_bounds(UNPRICED_LIMITS),
        'Environment': ['/'.join(epcs)+'\n'+flood.replace(' ', '\u00a0')
                        for epcs,flood in zip(EPC_BANDS,FLOOD_BANDS)],
    }


def overall_score(scores):
    rated = [score for score in scores if score is not None]
    if len(rated) < 3:
        return None
    mean = Decimal(sum(rated)) / len(rated)
    return float(mean.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))


def scorecard_rows(model, property_):
    metrics = model['metrics']
    assumptions = model['effective_assumptions']
    cash = assumptions['financing'] == 'cash'
    price, loan = metrics.get('purchase_price'), metrics.get('loan')
    leverage = round(100 * loan / price, 2) if price and loan is not None else None
    leverage_score = 1 + bisect_left(LEVERAGE_LIMITS, leverage) if leverage is not None else None
    cover = metrics.get('dscr')
    borrowing_score = 1 + sum(cover < threshold for threshold in COVER_MINIMUMS) if cover is not None else None
    if cash:
        leverage_score = borrowing_score = 1
    leverage_measure = pct(leverage)+' of price' if leverage is not None else ('Cash purchase' if cash else 'Unavailable')
    debt_measure = 'Cash purchase' if cash else (f'{cover:.2f}× debt cover' if cover is not None else 'Cover unavailable')
    debt_note = 'No debt service' if cash else 'Monthly payment: '+gbp(metrics.get('monthly_debt_payment'))

    months = model['monthly']
    lost_pct = None
    if months and all(r.get('scheduled_rent') is not None and r.get('lost_rent') is not None for r in months):
        scheduled = sum(r['scheduled_rent'] for r in months)
        if scheduled > 0:
            lost_pct = round(100 * sum(r['lost_rent'] for r in months) / scheduled, 2)
    occupancy_score = 1 + bisect_left(RENT_LOSS_LIMITS, lost_pct) if lost_pct is not None else None
    occupancy_measure = pct(lost_pct)+' rent lost over hold' if lost_pct is not None else 'Rent loss unavailable'
    stress = next((s['monthly_cashflow'] for s in model['scenarios'] if s['name']=='90% occupancy'),None)
    occupancy_note = 'Cash at 90% occupancy: '+gbp(stress)+' / month' if stress is not None else 'Vacancy impact unconfirmed'
    if property_.get('asset_class')=='commercial' and assumptions.get('lease_remaining_months') is not None:
        occupancy_note = f"Remaining tenant lease: {assumptions['lease_remaining_months']} months"

    costs = model['operating_costs']
    priced = [c['annual'] for c in costs if c['annual'] is not None]
    missing = len(costs) - len(priced)
    budget_score = 1 + bisect_left(UNPRICED_LIMITS, 100*missing/len(costs)) if costs else None
    budget_note = f'{missing} of {len(costs)} cost lines unpriced' if costs else 'Cost schedule unavailable'

    epc = str(property_.get('epc_rating') or '').strip().upper()
    flood = next((f.get('value') for f in model['property_context']['facts'] if f['label']=='River / sea flood risk'),None)
    epc_band = next((i for i,grades in enumerate(EPC_BANDS,1) if epc in grades),None)
    flood_band = next((i for i,level in enumerate(FLOOD_BANDS,1)
                       if level.lower()==str(flood).strip().lower()),None)
    environment_score = max(epc_band, flood_band) if epc_band is not None and flood_band is not None else None

    return [
        ('Leverage', leverage_measure, 'Loan: '+gbp(loan), leverage_score),
        ('Borrowing', debt_measure, debt_note, borrowing_score),
        ('Letting and occupancy', occupancy_measure, occupancy_note, occupancy_score),
        ('Management and budget', gbp(sum(priced))+' / year' if priced else 'Budget unconfirmed', budget_note, budget_score),
        ('Environment', 'EPC '+epc if epc_band else 'EPC unconfirmed',
         'River / sea flood risk: '+str(flood) if flood else 'Site flood rating unconfirmed', environment_score),
    ]
