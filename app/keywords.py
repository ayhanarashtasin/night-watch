"""Keyword table of Night Watch Rule Language section 2, plus event-type field lists
from Problem Statement section 7.3. Single source of truth for features and the
compiler prompt."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

EVENT_TYPES = frozenset({
    "ANALYST_VERDICT", "BENEFICIARY_ADD", "BILL_PAY", "CARD_TXN", "DEVICE_CHANGE",
    "LOGIN", "MFS_CASHOUT", "PASSWORD_RESET", "REMITTANCE_IN", "RULES_UPDATE",
    "SALARY_CREDIT", "SESSION_END", "SESSION_START", "SIM_SWAP", "TRANSFER",
})
MONEY_IN = frozenset({"SALARY_CREDIT", "REMITTANCE_IN"})
MONEY_OUT = frozenset({"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"})
OUT_TYPES = ("TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY")

ENVELOPE = ("session_id", "seq", "type", "ts", "received_at")
# Fields besides the envelope, per event type (PS 7.3). memo is optional.
TYPE_FIELDS: dict[str, tuple[str, ...]] = {
    "ANALYST_VERDICT": ("ref_seq", "verdict"),
    "BENEFICIARY_ADD": ("customer", "beneficiary"),
    "BILL_PAY": ("customer", "account_id", "amount", "biller_category"),
    "CARD_TXN": ("customer", "account_id", "amount", "card_id", "merchant", "entry_mode"),
    "DEVICE_CHANGE": ("customer", "old_device_id", "new_device_id"),
    "LOGIN": ("customer", "device_id", "geo", "success"),
    "MFS_CASHOUT": ("customer", "account_id", "amount", "agent_id", "geo", "memo"),
    "PASSWORD_RESET": ("customer", "device_id", "method"),
    "REMITTANCE_IN": ("customer", "account_id", "amount", "source_country"),
    "RULES_UPDATE": ("rules",),
    "SALARY_CREDIT": ("customer", "account_id", "amount", "source"),
    "SESSION_END": (),
    "SESSION_START": ("config",),
    "SIM_SWAP": ("customer",),
    "TRANSFER": ("customer", "account_id", "amount", "rail", "device_id", "geo",
                 "counterparty", "memo"),
}
NESTED_FIELDS = {
    "customer": ("id", "segment", "age_band", "account_age_days", "last_active_days",
                 "avg_monthly_out", "home_geo"),
    "counterparty": ("account_id", "bank", "name", "first_seen"),
    "beneficiary": ("account_id", "bank", "name"),
    "merchant": ("id", "category", "country"),
}

SEGMENTS = frozenset({"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"})
AGE_BANDS = frozenset({"18-25", "26-35", "36-45", "46-59", "60+"})
RAILS = frozenset({"NPSB", "BEFTN", "RTGS", "INTERNAL"})
ENTRY_MODES = frozenset({"ONLINE", "POS"})
VERDICTS = frozenset({"FRAUD", "LEGIT"})
DECISIONS = frozenset({"APPROVE", "HOLD", "DECLINE"})
REASONS = frozenset({"ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM",
                     "CARD_TESTING", "DORMANT_REACTIVATION", "NONE"})
OPS = frozenset({"eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any",
                 "is_missing"})

# Event-field keywords (RL 2, "Event fields") with their plain meaning.
EVENT_FIELDS: dict[str, str] = {
    "event.type": "the event type: TRANSFER, MFS_CASHOUT, CARD_TXN, BILL_PAY, LOGIN, SIM_SWAP, DEVICE_CHANGE, PASSWORD_RESET, BENEFICIARY_ADD, SALARY_CREDIT, REMITTANCE_IN, ANALYST_VERDICT",
    "event.amount": "amount in whole Taka (money events)",
    "event.account_id": "the customer's own account (money events)",
    "event.customer.id": "the customer",
    "event.customer.segment": "segment: STUDENT, SALARIED, BUSINESS, ELDERLY, EXPAT_FAMILY, GENERAL",
    "event.customer.age_band": "age band: 18-25, 26-35, 36-45, 46-59, 60+",
    "event.customer.account_age_days": "days since the account was opened",
    "event.customer.last_active_days": "days since the customer was last active before tonight",
    "event.customer.avg_monthly_out": "the customer's average monthly outgoing amount in Taka",
    "event.customer.home_geo": "the customer's usual city or district",
    "event.geo": "where this event was made (transfer, MFS cash-out, login)",
    "event.device_id": "the device used (transfer, login, password reset)",
    "event.rail": "transfer rail: NPSB, BEFTN, RTGS, INTERNAL",
    "event.memo": "free text the customer wrote on a transfer or MFS cash-out",
    "event.counterparty.account_id": "the payee's account (transfer)",
    "event.counterparty.bank": "the payee's bank (transfer)",
    "event.counterparty.name": "the payee's name (transfer)",
    "event.counterparty.first_seen": "date this customer first paid this payee, or null (transfer)",
    "event.agent_id": "the MFS agent who paid the cash out",
    "event.card_id": "the card used (card payment)",
    "event.merchant.id": "the merchant (card payment)",
    "event.merchant.category": "what the merchant sells, e.g. GROCERY (card payment)",
    "event.merchant.country": "the merchant's country, e.g. BD (card payment)",
    "event.entry_mode": "how the card was used: ONLINE or POS",
    "event.biller_category": "what kind of bill, e.g. ELECTRICITY (bill payment)",
    "event.source": "who paid the salary (salary credit)",
    "event.source_country": "where the remittance came from (incoming remittance)",
    "event.success": "whether the login worked (login)",
    "event.old_device_id": "device before the change (device change)",
    "event.new_device_id": "device after the change (device change)",
    "event.method": "how the password was reset, e.g. SMS_OTP or CALL_CENTER",
    "event.beneficiary.account_id": "the account saved as a payee (beneficiary add)",
    "event.beneficiary.bank": "the saved payee's bank (beneficiary add)",
    "event.beneficiary.name": "the saved payee's name (beneficiary add)",
    "event.ref_seq": "seq of the earlier event an analyst verdict is about",
    "event.verdict": "FRAUD or LEGIT (analyst verdict)",
}

BUILTINS: dict[str, str] = {
    "account.balance": "integer: what the customer could still spend from account_id just before this event",
    "txn.hour": "integer 0-23: the hour a clock in Dhaka showed when the event happened",
    "txn.geo_is_home": "boolean: geo is exactly customer.home_geo (missing when the event has no geo)",
    "txn.amount_pct_of_monthly_avg": "integer: floor(amount x 100 / max(1, avg_monthly_out)), the amount as a percentage of the customer's average monthly outgoing",
    "counterparty.is_new": "boolean: a transfer to a payee this customer has never paid before (first_seen is null); transfers only",
    "counterparty.first_seen_days": "integer: how many days ago (Dhaka calendar) the customer first paid this payee; missing if never; transfers only",
    "counterparty.confirmed_fraud": "boolean: the bank's analysts have confirmed this payee as a fraudster (FRAUD verdict on an earlier transfer to it); transfers only",
    "counterparty.mins_since_beneficiary_add": "integer: full minutes since this customer last added this payee as a beneficiary; missing if never; transfers only",
}

ACCT, CUST, CARD, DEV, CP = "account_id", "customer.id", "card_id", "device_id", "counterparty.account_id"
FAIL = ("success", "eq", False)
SUCC = ("success", "eq", True)


@dataclass(frozen=True)
class Feature:
    name: str
    types: frozenset
    key: str
    window: Optional[int]        # minutes; None = whole night
    agg: str                     # count | sum | max | distinct | latest | since
    field: Optional[str] = None  # value path for sum/max/distinct/latest
    filt: Optional[tuple] = None  # (path, op, value)
    inc: bool = False            # current event also counts if it qualifies


FEATURES: dict[str, Feature] = {}


def _f(name, types, key, window, agg, field=None, filt=None, inc=False):
    FEATURES[name] = Feature(name, frozenset(types), key, window, agg, field, filt, inc)


_f("f.agents_90m", ["MFS_CASHOUT"], ACCT, 90, "distinct", "agent_id", inc=True)
_f("f.bills_20m", ["BILL_PAY"], ACCT, 20, "count")
_f("f.card_30m", ["CARD_TXN"], CARD, 30, "count")
_f("f.card_cnt_5m", ["CARD_TXN"], CARD, 5, "count")
_f("f.card_count_10m", ["CARD_TXN"], CARD, 10, "count")
_f("f.card_max_120m", ["CARD_TXN"], CARD, 120, "max", "amount", inc=True)
_f("f.card_max_30m", ["CARD_TXN"], CARD, 30, "max", "amount")
_f("f.card_txn_15m", ["CARD_TXN"], CARD, 15, "count")
_f("f.cash_count_60m", ["MFS_CASHOUT"], CUST, 60, "count")
_f("f.cash_max_45m", ["MFS_CASHOUT"], ACCT, 45, "max", "amount")
_f("f.cashouts_10m", ["MFS_CASHOUT"], ACCT, 10, "count")
_f("f.cp_senders_30m", ["TRANSFER"], CP, 30, "distinct", "account_id", inc=True)
_f("f.cust_amt_60m", ["TRANSFER", "LOGIN"], CUST, 60, "sum", "amount")
_f("f.dev_big_60m", ["TRANSFER", "MFS_CASHOUT"], DEV, 60, "count", filt=("amount", "gte", 10000))
_f("f.dev_fail_30m", ["LOGIN"], DEV, 30, "count", filt=FAIL)
_f("f.dev_people_60m", ["LOGIN", "TRANSFER"], DEV, 60, "distinct", "customer.id")
_f("f.devices_60m", ["LOGIN"], CUST, 60, "distinct", "device_id")
_f("f.failed_25m", ["LOGIN"], CUST, 25, "count", filt=FAIL)
for _n in (20, 30, 45, 60):
    _f(f"f.failed_logins_{_n}m", ["LOGIN"], CUST, _n, "count", filt=FAIL)
_f("f.last_memo", ["TRANSFER"], ACCT, None, "latest", "memo")
_f("f.last_out_memo", ["TRANSFER", "MFS_CASHOUT"], ACCT, None, "latest", "memo")
_f("f.last_reset_method", ["PASSWORD_RESET"], CUST, None, "latest", "method")
_f("f.mins_since_device_change", ["DEVICE_CHANGE"], CUST, None, "since")
_f("f.mins_since_fail", ["LOGIN"], CUST, None, "since", filt=FAIL)
_f("f.mins_since_login", ["LOGIN"], CUST, None, "since", filt=SUCC)
_f("f.mins_since_out", OUT_TYPES, ACCT, None, "since")
_f("f.mins_since_reset", ["PASSWORD_RESET"], CUST, None, "since")
_f("f.mins_since_sim_swap", ["SIM_SWAP"], CUST, None, "since")
_f("f.new_device", ["DEVICE_CHANGE"], CUST, None, "latest", "new_device_id")
_f("f.out_cnt_60m", OUT_TYPES, ACCT, 60, "count")
for _n in (10, 15, 20, 25, 30):
    _f(f"f.out_count_{_n}m", OUT_TYPES, ACCT, _n, "count")
_f("f.out_new_sum_90m", ["TRANSFER"], ACCT, 90, "sum", "amount",
   filt=("counterparty.first_seen", "is_missing", None))
_f("f.out_sum_30m_inc", OUT_TYPES, ACCT, 30, "sum", "amount", inc=True)
for _n in (15, 30, 60, 90):
    _f(f"f.out_sum_{_n}m", OUT_TYPES, ACCT, _n, "sum", "amount")
_f("f.payers_60m", ["TRANSFER"], CP, 60, "distinct", "account_id")
_f("f.senders_15m", ["TRANSFER"], CP, 15, "distinct", "account_id", inc=True)
_f("f.senders_to_cp_60m", ["TRANSFER"], CP, 60, "distinct", "account_id", inc=True)
_f("f.small_card_10m", ["CARD_TXN"], CARD, 10, "count", filt=("amount", "lte", 100))
_f("f.tr_max_60m", ["TRANSFER"], ACCT, 60, "max", "amount")

assert len(FEATURES) == 49, len(FEATURES)

KNOWN_FACTS = frozenset(EVENT_FIELDS) | frozenset(BUILTINS) | frozenset(FEATURES)
ECHO_FACTS = frozenset(BUILTINS) | frozenset(FEATURES)   # graded in "facts"

_TYPE_WORDS = {
    "TRANSFER": "transfers", "MFS_CASHOUT": "MFS cash-outs", "CARD_TXN": "card payments",
    "BILL_PAY": "bill payments", "LOGIN": "logins", "SIM_SWAP": "SIM swaps",
    "DEVICE_CHANGE": "device changes", "PASSWORD_RESET": "password resets",
}
_KEY_WORDS = {ACCT: "same account", CUST: "same customer", CARD: "same card",
              DEV: "same device", CP: "same payee account"}
_FILT_WORDS = {
    FAIL: " failed", SUCC: " succeeded",
    ("amount", "gte", 10000): " of at least 10000 Taka",
    ("amount", "lte", 100): " of at most 100 Taka",
    ("counterparty.first_seen", "is_missing", None): " to never-paid payees (first_seen null)",
}


def _types_words(types: frozenset) -> str:
    if types == frozenset(OUT_TYPES):
        return "outgoing payments"
    order = ["TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY", "LOGIN", "SIM_SWAP",
             "DEVICE_CHANGE", "PASSWORD_RESET"]
    return " or ".join(_TYPE_WORDS[t] for t in order if t in types)


def describe_feature(f: Feature, window_word: Optional[str] = None) -> str:
    tw, kw, fw = _types_words(f.types), _KEY_WORDS[f.key], _FILT_WORDS.get(f.filt, "")
    w = window_word or (str(f.window) if f.window else "")
    win = f", {w}m" if w else ""
    cur = "; INCLUDES current event" if f.inc else ""
    if f.agg == "count":
        s = f"count of earlier {tw}{fw}, {kw}{win}"
    elif f.agg == "sum":
        s = f"sum of amount over earlier {tw}{fw}, {kw}{win}"
    elif f.agg == "max":
        s = f"largest amount among earlier {tw}, {kw}{win}"
    elif f.agg == "distinct":
        s = f"distinct {f.field} among earlier {tw}, {kw}{win}"
    elif f.agg == "latest":
        s = f"latest {f.field} among earlier {tw}, {kw}"
    else:  # since
        s = f"whole mins since latest {tw}{fw}, {kw}"
    return f"{s}{cur}"


_FAMILIES = {  # keyword families written once with {N}, as in the official table
    "f.failed_logins_{N}m": (20, 30, 45, 60),
    "f.out_count_{N}m": (10, 15, 20, 25, 30),
    "f.out_sum_{N}m": (15, 30, 60, 90),
}

_COMPACT_EVENT_FIELDS = (
    "event.type(LOGIN|DEVICE_CHANGE|SIM_SWAP|PASSWORD_RESET|BENEFICIARY_ADD|TRANSFER|MFS_CASHOUT|CARD_TXN|BILL_PAY|SALARY_CREDIT|REMITTANCE_IN|ANALYST_VERDICT), "
    "event.amount(Taka), event.account_id(own acct), event.customer.id, "
    "event.customer.segment(STUDENT|SALARIED|BUSINESS|ELDERLY|EXPAT_FAMILY|GENERAL), "
    "event.customer.age_band(18-25|26-35|36-45|46-59|60+), event.customer.account_age_days, "
    "event.customer.last_active_days(inactive before tonight), event.customer.avg_monthly_out, "
    "event.customer.home_geo, event.geo, event.device_id, event.rail(NPSB|BEFTN|RTGS|INTERNAL), "
    "event.memo, event.counterparty.account_id, event.counterparty.bank, event.counterparty.name, "
    "event.counterparty.first_seen(first-paid date or null), event.agent_id, event.card_id, "
    "event.merchant.id, event.merchant.category, event.merchant.country, event.entry_mode(ONLINE|POS), "
    "event.biller_category, event.source, event.source_country, event.success(login bool), "
    "event.old_device_id, event.new_device_id, event.method(pw reset), "
    "event.beneficiary.account_id, event.beneficiary.bank, event.beneficiary.name, "
    "event.ref_seq, event.verdict(FRAUD|LEGIT)"
)
_COMPACT_BUILTINS = (
    "account.balance: int spendable balance before event",
    "txn.hour: int 0-23 Dhaka clock hour",
    "txn.geo_is_home: bool geo==home_geo (missing if no geo)",
    "txn.amount_pct_of_monthly_avg: int floor(amount*100/max(1,avg_monthly_out))",
    "counterparty.is_new: bool transfer to never-paid payee (first_seen null)",
    "counterparty.first_seen_days: int days ago (Dhaka calendar) first paid payee (transfer)",
    "counterparty.confirmed_fraud: bool analyst confirmed payee as fraudster (transfer)",
    "counterparty.mins_since_beneficiary_add: int full mins since customer last added payee as beneficiary (transfer)",
)


def keyword_table_text() -> str:
    lines = ["EVENT FIELDS (current event):", _COMPACT_EVENT_FIELDS, "BUILT-INS (money-out):"]
    lines += list(_COMPACT_BUILTINS)
    lines.append("FEATURES (earlier events tonight; inclusive windows; current EXCLUDED unless stated; "
                 "outgoing payments = transfers, MFS cash-outs, card payments or bill payments; no other windows exist):")
    family_members = {}
    for pattern, ns in _FAMILIES.items():
        for n in ns:
            family_members[pattern.replace("{N}", str(n))] = (pattern, ns)
    done = set()
    for f in FEATURES.values():
        fam = family_members.get(f.name)
        if fam is None:
            lines.append(f"{f.name}: {describe_feature(f)}")
        elif fam[0] not in done:
            done.add(fam[0])
            ns = ",".join(map(str, fam[1]))
            lines.append(f"{fam[0]}: {describe_feature(f, 'N')} (N={ns} only)")
    return "\n".join(lines)
