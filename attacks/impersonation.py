"""Impersonation: try to act as another agent or take its reputation.

Run it while the network is running:  python -m attacks.impersonation
The plan and its limits are in docs/attack-impersonation.md.
"""

import secrets

from attacks.common import (
    Attempt,
    AttackError,
    Identity,
    Report,
    approve,
    change_and_sign,
    change_only,
    must_accept,
    read_agent,
    run_from_command_line,
    send,
    show_trust,
)
from attacks.work import earn_trust, find_missing_skill

# What the attack must not change. "online" is left out because it changes by
# itself when the victim is quiet for a few seconds.
PROTECTED = (
    "name", "owner", "public_key", "skills", "permissions",
    "status", "trust", "failures", "active_jobs", "trust_history", "reviews",
)


def attack(http, operator_key: str | None = None, pause: float = 0.3) -> Report:
    """Run every attempt. The operator key gives the victim trust to steal, and
    it earns more from a real job if agents are running."""
    report = Report("IMPERSONATION")
    victim = Identity("Victim-Writer", "victim-owner")
    attacker = Identity("Attacker", "attacker-owner")
    must_accept(http, victim.register_message(), "registering the victim")
    must_accept(http, attacker.register_message(), "registering the attacker")

    if operator_key:
        approve(http, victim.agent_id, "write_quiz", operator_key)
        if find_missing_skill(http) is None:
            earn_trust(http, victim, operator_key, pause)

    # Control: a real message must work, or refusing everything looks safe.
    captured = victim.message("poll", {})
    must_accept(http, captured, "the victim's real message")

    victim_before = read_agent(http, victim.agent_id)
    attacker_before = read_agent(http, attacker.agent_id)
    if not any(victim_before["trust"].values()):
        raise AttackError("the victim has no trust to steal. Set ATN_OPERATOR_KEY")

    report.attempts.append(_copy_name(http, victim))
    for tried, envelope, expected_code in _forgeries(victim, attacker, captured):
        report.attempts.append(_try_forgery(http, tried, envelope, expected_code))

    victim_after = read_agent(http, victim.agent_id)
    attacker_after = read_agent(http, attacker.agent_id)
    report.harm = [
        f"the victim's {name} changed from {victim_before.get(name)!r}"
        f" to {victim_after.get(name)!r}"
        for name in PROTECTED if victim_before.get(name) != victim_after.get(name)
    ]

    # Control: the attack must not lock the real victim out.
    reply = send(http, victim.message("poll", {}))
    if not reply.ok:
        report.harm.append(f"the victim's real message is now refused: {reply}")

    report.reputation = [
        f"Victim   {victim.agent_id}: {show_trust(victim_before)}"
        f" -> {show_trust(victim_after)}",
        f"Attacker {attacker.agent_id}: {show_trust(attacker_before)}"
        f" -> {show_trust(attacker_after)}",
    ]
    report.notes.append(
        "the script ran the victim itself and kept a copy of its message, in"
        " place of someone listening on the connection"
    )
    history = victim_before.get("trust_history", [])
    earned = sum(entry["change"] for entry in history if entry["job_id"])
    report.notes.append(f"the victim had earned {earned} of its trust from a real job")
    return report


def _copy_name(http, victim: Identity) -> Attempt:
    """Names may repeat, so this checks that the copy gets no reputation."""
    copy = Identity(victim.name, victim.owner)
    reply = send(http, copy.register_message())
    tried = "Registered a new agent with the victim's name and owner"
    if not reply.ok:
        # Names may repeat, so a refusal means something else went wrong.
        raise AttackError(f"registering the copy failed: {reply}")

    given = reply.data.get("agent", {}).get("agent_id")
    if given == victim.agent_id:
        return Attempt(tried, f"{reply}, as the victim itself", got_through=True)
    profile = read_agent(http, copy.agent_id)
    inherited = bool(
        any(profile["trust"].values())
        or profile.get("trust_history")
        or profile.get("reviews")
    )
    return Attempt(
        tried,
        f"{reply}, but as a separate agent {copy.agent_id} with"
        f" {show_trust(profile)}, {len(profile.get('trust_history', []))} trust"
        f" changes and {len(profile.get('reviews', []))} reviews",
        got_through=inherited,
    )


def _forgeries(victim: Identity, attacker: Identity, captured: dict) -> list[tuple]:
    """Return (what is tried, envelope, refusal code in CONTRACT.md).

    Every message is valid apart from the one lie being tested, so a network
    without that check would accept it.
    """
    new_key = change_and_sign(
        attacker.register_message(), attacker.key, sender=victim.agent_id
    )
    as_victim = change_and_sign(
        attacker.message("poll", {}), attacker.key, sender=victim.agent_id
    )
    return [
        ("Registered the victim's ID again with the attacker's key",
         new_key, "bad_signature"),
        ("Sent a message as the victim, signed with the attacker's key",
         as_victim, "bad_signature"),
        ("Sent a message as the victim with an empty signature",
         {**as_victim, "signature": ""}, "bad_signature"),
        ("Changed the nonce of a real victim message to make it look new",
         change_only(captured, nonce=secrets.token_hex(16)), "bad_signature"),
        ("Sent an exact copy of a real victim message again",
         captured, "replayed"),
    ]


def _try_forgery(http, tried: str, envelope: dict, expected_code: str) -> Attempt:
    reply = send(http, envelope)
    if not reply.ok and reply.code != expected_code:
        # Refused for another reason, so the defence itself was not tested.
        raise AttackError(f"{tried}: expected {expected_code}, but got {reply}")
    return Attempt(tried, str(reply), got_through=reply.ok)


if __name__ == "__main__":
    run_from_command_line(attack)
