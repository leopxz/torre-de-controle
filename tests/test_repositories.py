from sqlalchemy.orm import Session

from torre.models import Automation
from torre.repositories.automations import SqlAlchemyAutomationRepository


def _new_automation(name: str = "monitor-incidentes") -> Automation:
    return Automation(name=name, platform="python", heartbeat_interval_min=10)


def test_add_generates_id_and_created_at(session: Session) -> None:
    repo = SqlAlchemyAutomationRepository(session)

    automation = repo.add(_new_automation())

    assert automation.id > 0
    assert automation.active is True
    assert automation.created_at.tzinfo is not None


def test_get_returns_none_when_missing(session: Session) -> None:
    repo = SqlAlchemyAutomationRepository(session)

    assert repo.get(99999) is None


def test_list_all_returns_in_id_order(session: Session) -> None:
    repo = SqlAlchemyAutomationRepository(session)
    repo.add(_new_automation("primeira"))
    repo.add(_new_automation("segunda"))

    names = [automation.name for automation in repo.list_all()]

    assert names == ["primeira", "segunda"]


def test_delete_removes_automation(session: Session) -> None:
    repo = SqlAlchemyAutomationRepository(session)
    automation = repo.add(_new_automation())
    automation_id = automation.id

    repo.delete(automation)

    assert repo.get(automation_id) is None


def test_get_by_name_finds_automation(session: Session) -> None:
    repo = SqlAlchemyAutomationRepository(session)
    repo.add(_new_automation("elogio-diario"))

    found = repo.get_by_name("elogio-diario")

    assert found is not None
    assert found.name == "elogio-diario"
    assert repo.get_by_name("nao-existe") is None
