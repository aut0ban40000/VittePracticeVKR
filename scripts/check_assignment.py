"""Два консультанта одновременно открывают новое обращение в дисковой SQLite."""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from django import setup
from django.contrib.auth import get_user_model
from django.db import connections

def check():
    from consultation.models import Membership, Ticket
    from consultation.workflow import WorkflowConflict, claim

    first = get_user_model().objects.get(username="demo-consultant")
    second = get_user_model().objects.create_user(username="check-second-staff")
    Membership.objects.create(user=second, role=Membership.Role.CONSULTANT)
    ticket = Ticket.objects.get(subject="Документы для поступления после колледжа")
    barrier = Barrier(2)

    def try_claim(user_id):
        actor = get_user_model().objects.get(pk=user_id)
        shared = Ticket.objects.get(pk=ticket.pk)
        barrier.wait(timeout=10)
        try:
            claim(shared, actor)
            return "appointed"
        except WorkflowConflict:
            return "conflict"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(try_claim, [first.pk, second.pk]))
    assert sorted(outcomes) == ["appointed", "conflict"], outcomes
    ticket.refresh_from_db()
    assert ticket.assignee_id in {first.pk, second.pk}
    assert ticket.events.filter(current=Ticket.Status.ACTIVE).count() == 1
    print("Параллельное назначение: один консультант взял обращение, второй получил сообщение.")

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    with tempfile.TemporaryDirectory() as scratch:
        os.environ.pop("DATABASE_URL", None)
        os.environ.update(DJANGO_LOCAL_MODE="1", DJANGO_DEBUG="0", MUIV_DEMO_MODE="1",
                          MUIV_SQLITE_PATH=str(Path(scratch) / "assignment.sqlite3"),
                          DJANGO_SETTINGS_MODULE="muiv.settings")
        for command in (["migrate", "--noinput"], ["init_demo"]):
            subprocess.run([sys.executable, "manage.py", *command], cwd=root,
                           check=True, stdout=subprocess.DEVNULL)
        setup()
        check()
        connections.close_all()
