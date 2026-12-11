"""Credential-free reservation ledger for future metered Studio adapters.

Integer microcurrency units and explicit denomination only; this does not call
any provider or predict real billing. Unknown charges occupy the whole reservation.
"""
from threading import RLock

class Budget:
    def __init__(self,currency,cap_micro,cap_tokens):
        if type(currency) is not str or len(currency)!=3 or not currency.isascii() or not currency.isalpha() or currency!=currency.upper():raise ValueError('ISO currency required')
        if type(cap_micro) is not int or type(cap_tokens) is not int or min(cap_micro,cap_tokens)<0:raise ValueError('Invalid cap')
        self.currency,self.cap_micro,self.cap_tokens=currency,cap_micro,cap_tokens
        self._entries={}
        self._lock=RLock()

    @staticmethod
    def _numbers(a,b):
        if type(a) is not int or type(b) is not int or min(a,b)<0: raise ValueError('Nonnegative integer cost and token bounds required')

    def totals(self):
        with self._lock:
            return {
                'count':len(self._entries),
                'micro_held_or_charged':sum(v['micro'] for v in self._entries.values()),
                'tokens_held_or_used':sum(v['tokens'] for v in self._entries.values()),
                'unresolved':sum(v['status']=='unknown' for v in self._entries.values())}

    def reserve(self,request_id,currency,worst_micro,worst_tokens):
        with self._lock:
            self._numbers(worst_micro,worst_tokens)
            if not isinstance(request_id,str) or not request_id or currency!=self.currency:raise ValueError('Invalid reservation identity/currency')
            if request_id in self._entries:raise ValueError('Duplicate request reservation')
            used=self.totals()
            if worst_micro+used['micro_held_or_charged']>self.cap_micro or worst_tokens+used['tokens_held_or_used']>self.cap_tokens:
                return False
            self._entries[request_id]={'micro':worst_micro,'tokens':worst_tokens,'status':'in_flight'}
            return True

    def unknown(self,request_id):
        with self._lock:
            v=self._entries[request_id]
            if v['status']!='in_flight':raise ValueError('Request is not in flight')
            v['status']='unknown'

    def settle(self,request_id,currency,actual_micro,actual_tokens):
        with self._lock:
            self._numbers(actual_micro,actual_tokens)
            v=self._entries[request_id]
            if currency!=self.currency or v['status']=='settled':raise ValueError('Unreconciled denomination or duplicate settlement')
            if actual_micro>v['micro'] or actual_tokens>v['tokens']:
                v.update(status='unknown',micro=max(actual_micro,v['micro']),tokens=max(actual_tokens,v['tokens']))
                return False
            v.update(status='settled',micro=actual_micro,tokens=actual_tokens)
            return True
