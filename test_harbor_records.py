import json
import stat
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import fixtures
from decision_layer import ToolGate
from gate_wiring import PaymentRunner, build_payment_gate
from harbor_record import action_hash, policy_digest
from paypal_client import MockOrdersClient


LADDER = fixtures.LADDERS["C"]


def make_runner(path=None, signing_key=None):
    gate = build_payment_gate(quote_currency=LADDER.currency)
    client = MockOrdersClient()
    runner = PaymentRunner(
        gate,
        client,
        harbor_records_path=path,
        harbor_signing_key=signing_key,
    )
    return runner, client


def read_records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def assert_hashes(records):
    for record in records:
        base = {
            key: value for key, value in record.items()
            if key not in {"recordHash", "signature"}
        }
        assert record["recordHash"] == policy_digest(base)
        assert record["actionHash"] == action_hash(record["action"])


@pytest.mark.parametrize(
    ("scenario", "decision", "status"),
    [
        (fixtures.scenario_s1, "allow", "captured"),
        (fixtures.scenario_s2, "needs-approval", "held"),
        (fixtures.scenario_s4, "needs-approval", "held"),
    ],
)
def test_gate_decisions_are_recorded_without_changing_attempt_status(
    tmp_path, scenario, decision, status
):
    path = tmp_path / "records.jsonl"
    runner, _ = make_runner(path)
    baseline, _ = make_runner()
    evidence, payment = scenario(LADDER)

    result = runner.attempt(evidence, payment)
    baseline_result = baseline.attempt(evidence, payment)

    assert result.status == baseline_result.status == status
    record = read_records(path)[0]
    assert record["decision"] == decision
    assert record["action"] == {
        "kind": "purchase",
        "amountMinor": payment.amount_cents,
        "currency": payment.currency,
        "target": payment.payee,
    }
    assert record["reason"] == result.gate.reason
    assert record["approval"] is None
    assert record["scenario"] is None
    assert len(runner.harbor_records) == 1


def test_wrong_currency_is_denied_and_recorded(tmp_path):
    path = tmp_path / "records.jsonl"
    runner, _ = make_runner(path)
    baseline, _ = make_runner()
    evidence, payment = fixtures.scenario_s1(LADDER)
    payment = replace(payment, currency="USD")

    result = runner.attempt(evidence, payment)
    baseline_result = baseline.attempt(evidence, payment)

    assert result.status == baseline_result.status == "denied"
    assert read_records(path)[0]["decision"] == "deny"


@pytest.mark.parametrize(
    "payment_changes",
    [
        {"amount_cents": True},
        {"payee": ""},
        {"currency": "cad"},
        {"payee": "a\nb"},
        {"amount_cents": 2**53},
    ],
)
def test_unexpressible_payment_emits_no_record_and_keeps_attempt_result(
    tmp_path, payment_changes
):
    path = tmp_path / "records.jsonl"
    runner, _ = make_runner(path)
    baseline, _ = make_runner()
    evidence, payment = fixtures.scenario_s1(LADDER)
    payment = replace(payment, **payment_changes)

    result = runner.attempt(evidence, payment)
    baseline_result = baseline.attempt(evidence, payment)

    assert result.status == baseline_result.status
    assert not path.exists()
    assert runner.harbor_records == []


def test_records_resume_chain_and_recompute_hashes(tmp_path):
    path = tmp_path / "records.jsonl"
    first, _ = make_runner(path)
    first.attempt(*fixtures.scenario_s1(LADDER))
    second, _ = make_runner(path)
    second.attempt(*fixtures.scenario_s2(LADDER))

    records = read_records(path)
    assert [record["sequence"] for record in records] == [0, 1]
    assert records[0]["prev"] is None
    assert records[1]["prev"] == records[0]["recordHash"]
    lines = path.read_text().splitlines(keepends=True)
    assert first.harbor_records == [lines[0]]
    assert second.harbor_records == [lines[1]]
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert_hashes(records)


def test_policy_digest_uses_integer_milli_threshold(tmp_path):
    path = tmp_path / "records.jsonl"
    runner, _ = make_runner(path)
    runner.attempt(*fixtures.scenario_s1(LADDER))

    record = read_records(path)[0]
    profile = {
        "allow_tools": [],
        "deny_tools": [],
        "deny_arg_patterns": [
            [tool, pattern.pattern]
            for tool, pattern in runner.gate.deny_arg_patterns
        ],
        "screen_threshold_milli": 800,
    }
    assert record["policy"] == {
        "source": None,
        "digest": policy_digest(profile),
    }


def test_policy_digest_uses_none_without_screen_router(tmp_path):
    path = tmp_path / "records.jsonl"
    runner = PaymentRunner(
        ToolGate(),
        MockOrdersClient(),
        harbor_records_path=str(path),
    )
    runner.attempt(*fixtures.scenario_s1(LADDER))

    record = read_records(path)[0]
    assert record["policy"] == {
        "source": None,
        "digest": policy_digest({
            "allow_tools": [],
            "deny_tools": [],
            "deny_arg_patterns": [],
            "screen_threshold_milli": None,
        }),
    }


def test_open_failure_propagates_before_advancing_recorder(tmp_path):
    path = tmp_path / "records.jsonl"
    runner, client = make_runner(path)
    path.mkdir()

    with pytest.raises(OSError):
        runner.attempt(*fixtures.scenario_s1(LADDER))
    assert client.orders == {}

    path.rmdir()
    runner.attempt(*fixtures.scenario_s1(LADDER))
    record = read_records(path)[0]
    assert record["sequence"] == 0
    assert record["prev"] is None


def test_signed_run_signs_every_record(tmp_path):
    private_key = Ed25519PrivateKey.generate()
    signing_key = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    path = tmp_path / "signed.jsonl"
    runner, _ = make_runner(path, signing_key)
    runner.attempt(*fixtures.scenario_s1(LADDER))
    runner.attempt(*fixtures.scenario_s2(LADDER))

    records = read_records(path)
    assert len(records) == 2
    assert all(
        record["signature"]["alg"] == "Ed25519"
        for record in records
    )
    assert_hashes(records)


def test_capture_failure_does_not_add_an_extra_record(tmp_path):
    path = tmp_path / "records.jsonl"
    runner, client = make_runner(path)
    client.fail_capture_with = "INSTRUMENT_DECLINED"

    result = runner.attempt(*fixtures.scenario_s1(LADDER))

    assert result.status == "capture_failed"
    assert len(read_records(path)) == 1
