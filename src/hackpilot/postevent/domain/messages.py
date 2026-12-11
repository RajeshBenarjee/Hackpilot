"""Personalised email texts."""

from hackpilot.postevent.domain.entities import Recipient


def first_name(name: str) -> str:
    return name.split()[0] if name.split() else "there"


def thank_you_email(r: Recipient, event: str, feedback_link: str) -> tuple[str, str]:
    if r.award:
        result = f"Congratulations: team {r.team_name} was awarded {r.award}!"
        subject = f"{event}: congratulations, {r.award}!"
    else:
        result = f"Thank you for building with team {r.team_name} in the {r.track} track."
        subject = f"{event}: your certificate"
    body = (
        f"Hi {first_name(r.name)},\n\n{result}\n\n"
        "Your certificate is attached (PDF).\n\n"
        f"Two minutes of feedback helps us make the next edition better: {feedback_link}\n\n"
        "Thank you for coming!\nThe organizing team"
    )
    return subject, body


def reminder_email(r: Recipient, event: str, feedback_link: str) -> tuple[str, str]:
    body = (
        f"Hi {first_name(r.name)},\n\n"
        f"We'd love to hear how {event} went for you. The feedback form takes two minutes: "
        f"{feedback_link}\n\nThank you!\nThe organizing team"
    )
    return f"{event}: 2 minutes of feedback?", body
