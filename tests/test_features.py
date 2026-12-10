"""Hand-computed feature values from the Rule Language keyword table (synthetic data)."""
from app.features import FactReader, compute_feature
from app.keywords import FEATURES
from app.validator import ts_epoch

T = "2026-12-10T23:30:00+06:00"
TE = ts_epoch(T)


def at(minutes_before, seconds=0):
    return TE - minutes_before * 60 - seconds


def H(seq, typ, mins, cust="C-1", acct="A-1", secs=0, **kw):
    ev = {"type": typ, "customer": {"id": cust}}
    if acct is not None:
        ev["account_id"] = acct
    ev.update(kw)
    return (seq, typ, at(mins, secs), ev)


def cur(typ, cust="C-1", acct="A-1", **kw):
    ev = {"type": typ, "ts": T, "customer": {"id": cust, "home_geo": "Dhaka", "avg_monthly_out": 0}}
    if acct is not None:
        ev["account_id"] = acct
    ev.update(kw)
    return ev


def f(name, ev, hist):
    return compute_feature(FEATURES[name], ev, TE, hist)


def test_distinct_agents_with_current():
    hist = [H(1, "MFS_CASHOUT", 80, agent_id="AG1"), H(2, "MFS_CASHOUT", 20, agent_id="AG2"),
            H(3, "MFS_CASHOUT", 10, agent_id="AG1"), H(4, "MFS_CASHOUT", 95, agent_id="AG9")]
    assert f("f.agents_90m", cur("MFS_CASHOUT", agent_id="AG3"), hist) == 3
    assert f("f.agents_90m", cur("MFS_CASHOUT", agent_id="AG1"), hist) == 2
    assert f("f.agents_90m", cur("TRANSFER"), hist) == 2      # current not an MFS cash-out


def test_payee_sender_features():
    hist = [H(1, "TRANSFER", 50, acct="A-1", counterparty={"account_id": "X-1"}),
            H(2, "TRANSFER", 20, acct="A-2", counterparty={"account_id": "X-1"}),
            H(3, "TRANSFER", 5, acct="A-2", counterparty={"account_id": "X-1"}),
            H(4, "TRANSFER", 5, acct="A-4", counterparty={"account_id": "X-2"})]
    ev = cur("TRANSFER", acct="A-3", counterparty={"account_id": "X-1"})
    assert f("f.payers_60m", ev, hist) == 2            # A-1, A-2; current excluded
    assert f("f.senders_to_cp_60m", ev, hist) == 3     # + current A-3
    assert f("f.cp_senders_30m", ev, hist) == 2        # A-2 (x2) + A-3
    assert f("f.senders_15m", ev, hist) == 2           # A-2 + A-3


def test_latest_value_features():
    hist = [H(1, "TRANSFER", 50, memo="first"), H(2, "MFS_CASHOUT", 40, memo="cash"),
            H(3, "TRANSFER", 30)]
    assert f("f.last_memo", cur("TRANSFER"), hist) is None          # latest transfer has no memo
    assert f("f.last_out_memo", cur("TRANSFER"), hist) is None      # latest out (seq 3) has none
    hist2 = hist[:2]
    assert f("f.last_out_memo", cur("CARD_TXN"), hist2) == "cash"
    assert f("f.last_memo", cur("CARD_TXN"), hist2) == "first"
    resets = [H(1, "PASSWORD_RESET", 70, acct=None, method="SMS_OTP"),
              H(2, "PASSWORD_RESET", 12, acct=None, method="CALL_CENTER")]
    assert f("f.last_reset_method", cur("TRANSFER"), resets) == "CALL_CENTER"
    assert f("f.mins_since_reset", cur("TRANSFER"), resets) == 12
    dev = [H(1, "DEVICE_CHANGE", 33, acct=None, secs=59, new_device_id="D-9", old_device_id="D-1")]
    assert f("f.new_device", cur("TRANSFER"), dev) == "D-9"
    assert f("f.mins_since_device_change", cur("TRANSFER"), dev) == 33   # 33m59s rounds down


def test_login_features():
    hist = [H(1, "LOGIN", 45, acct=None, success=False, device_id="D-1"),
            H(2, "LOGIN", 45, acct=None, secs=1, success=False, device_id="D-1"),
            H(3, "LOGIN", 20, acct=None, success=True, device_id="D-2"),
            H(4, "LOGIN", 10, acct=None, success=False, device_id="D-1"),
            H(5, "LOGIN", 5, cust="C-2", acct=None, success=False, device_id="D-1")]
    ev = cur("TRANSFER", device_id="D-1")
    assert f("f.failed_logins_45m", ev, hist) == 2     # exactly 45 min counts; 45m01s does not
    assert f("f.failed_25m", ev, hist) == 1
    assert f("f.mins_since_fail", ev, hist) == 10
    assert f("f.mins_since_login", ev, hist) == 20
    assert f("f.devices_60m", ev, hist) == 2           # D-1, D-2 for C-1
    assert f("f.dev_fail_30m", ev, hist) == 2          # device D-1: seq 4 (C-1) + seq 5 (C-2)
    assert f("f.dev_people_60m", ev, hist) == 2        # C-1, C-2 on D-1
    assert f("f.cust_amt_60m", ev, hist) == 0          # logins carry no amount


def test_amount_filters_and_missing_keys():
    hist = [H(1, "TRANSFER", 30, device_id="D-1", amount=15000,
              counterparty={"account_id": "X-1", "first_seen": None}),
            H(2, "TRANSFER", 20, device_id="D-1", amount=9999,
              counterparty={"account_id": "X-2", "first_seen": "2026-01-01"}),
            H(3, "MFS_CASHOUT", 10, amount=20000, agent_id="AG"),
            H(4, "CARD_TXN", 9, card_id="K", amount=100), H(5, "CARD_TXN", 8, card_id="K", amount=101),
            H(6, "CARD_TXN", 3, card_id="K", amount=50), H(7, "LOGIN", 2, acct=None, success=True)]
    tr = cur("TRANSFER", device_id="D-1", amount=1)
    assert f("f.dev_big_60m", tr, hist) == 1            # MFS cash-outs have no device_id
    assert f("f.dev_big_60m", cur("MFS_CASHOUT", amount=5), hist) is None   # current lacks device
    assert f("f.out_new_sum_90m", tr, hist) == 15000
    assert f("f.cust_amt_60m", tr, hist) == 15000 + 9999
    card = cur("CARD_TXN", card_id="K", amount=900)
    assert f("f.small_card_10m", card, hist) == 2       # 100 and 50 (at most 100)
    assert f("f.card_cnt_5m", card, hist) == 1
    assert f("f.card_max_120m", card, hist) == 900      # current counts
    assert f("f.card_max_30m", card, hist) == 101
    assert f("f.card_30m", tr, hist) is None            # transfer has no card_id
    assert f("f.tr_max_60m", card, hist) == 15000
    assert f("f.cash_count_60m", tr, hist) == 1         # keyed by customer
    assert f("f.bills_20m", tr, hist) == 0


def test_builtins():
    class S:
        balances = {"A-1": 777}
        confirmed_fraud = {"X-BAD"}
        history = [H(1, "BENEFICIARY_ADD", 31, acct=None, secs=30, beneficiary={"account_id": "X-1"}),
                   H(2, "BENEFICIARY_ADD", 5, acct=None, beneficiary={"account_id": "X-2"})]
    ev = cur("TRANSFER", amount=250, geo="Dhaka",
             counterparty={"account_id": "X-1", "first_seen": "2026-12-01"})
    r = FactReader(ev, TE, S())
    assert r.value("account.balance") == 777
    assert r.value("txn.hour") == 23
    assert r.value("txn.geo_is_home") is True
    assert r.value("txn.amount_pct_of_monthly_avg") == 25000   # avg 0 -> divide by 1
    assert r.value("counterparty.is_new") is False
    assert r.value("counterparty.first_seen_days") == 9
    assert r.value("counterparty.confirmed_fraud") is False
    assert r.value("counterparty.mins_since_beneficiary_add") == 31
    assert r.value("unknown.risk_score") is None
    card = cur("CARD_TXN", amount=5, card_id="K")
    rc = FactReader(card, TE, S())
    assert rc.value("counterparty.is_new") is None and rc.value("txn.geo_is_home") is None
