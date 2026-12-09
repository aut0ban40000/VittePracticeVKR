import json
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from admissions.models import Campaign, Direction, FAQ, GuideEntry, Milestone, Profile, Source, Tuition

class Command(BaseCommand):
    help = "Загружает сверенный справочник московского МУИВ из локального JSON."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, default=settings.BASE_DIR / "data/muiv_public.json")

    @transaction.atomic
    def handle(self, *args, **options):
        with options["file"].open(encoding="utf-8") as file:
            snapshot = json.load(file)
        metadata = snapshot["metadata"]
        data = snapshot["tables"]

        sources = {}
        for row in data["sources"]:
            host = urlsplit(row["url"]).hostname or ""
            official = host == "muiv.ru" or host.endswith(".muiv.ru")
            confirmed = official and row["status"] in {"проверено", "проверено по странице PDF"}
            source, _ = Source.objects.update_or_create(key=row["id"], defaults={
                "title": row["title"], "url": row["url"], "checked_on": row["checked_on"],
                "status": row["status"], "note": row["note"], "official": official,
                "confirmed": confirmed,
            })
            sources[row["id"]] = source

        directions = {}
        for row in data["directions"]:
            if row["campus"] != "Москва":
                raise CommandError("В справочник этого сервиса загружается только московская площадка.")
            direction, _ = Direction.objects.update_or_create(code=row["code"], defaults={
                "title": row["title"], "level": row["level"], "campus": row["campus"],
                "source": sources[row["source_id"]],
            })
            directions[row["code"]] = direction

        for row in data["profiles"]:
            Profile.objects.update_or_create(key=row["id"], defaults={
                "direction": directions[row["direction_code"]], "title": row["title"],
                "forms": row["forms"], "source": sources[row["source_id"]],
                "details_source": sources.get(row["details_source_id"]),
                "forms_source": sources.get(row["forms_source_id"]),
            })

        year = metadata["tuition_year"]
        campaign, _ = Campaign.objects.update_or_create(label=year, defaults={
            "checked_on": metadata["snapshot_on"], "archived": True,
        })
        for row in data["tuition"]:
            source = sources[row["source_id"]]
            if not source.confirmed or row["academic_year"] != year or row["campus"] != "Москва":
                raise CommandError("Обнаружена цена за пределами проверенной кампании.")
            Tuition.objects.update_or_create(key=row["id"], defaults={
                "direction": directions[row["direction_code"]], "campaign": campaign,
                "campus": row["campus"], "course": row["course"], "form": row["form"],
                "method": row["method"], "prior_education": row["prior_education"],
                "duration_months": row["duration_months"], "semesters": row["semesters"],
                "price_per_semester": row["price_per_semester_rub"], "source": source,
                "source_locator": row["source_locator"],
            })

        for row in data["calendar"]:
            source = sources[row["source_id"]]
            if not source.confirmed or row["academic_year"] != year:
                raise CommandError("Обнаружен срок за пределами проверенной кампании.")
            Milestone.objects.update_or_create(key=row["id"], defaults={
                "campaign": campaign, "event": row["event"], "date": row["date"],
                "time": row["time"] or None, "detail": row["detail"],
                "timezone": row["timezone"], "source": source,
            })

        guide_tables = {
            "contacts": GuideEntry.Kind.CONTACT,
            "admission_documents": GuideEntry.Kind.DOCUMENT,
            "submission_channels": GuideEntry.Kind.CHANNEL,
            "admission_steps": GuideEntry.Kind.STEP,
        }
        for table, kind in guide_tables.items():
            for position, row in enumerate(data[table], 1):
                GuideEntry.objects.update_or_create(kind=kind, key=row["id"], defaults={
                    "title": row["label"], "value": row["value"], "note": row["note"],
                    "source": sources[row["source_id"]], "position": position,
                })

        for position, row in enumerate(data["faq"], 1):
            FAQ.objects.update_or_create(key=row["id"], defaults={
                "question": row["question"], "answer": row["answer"], "position": position,
                "source": sources[row["source_id"]],
            })

        self.stdout.write(self.style.SUCCESS(
            f"Справочник обновлен: {len(directions)} направлений, {len(sources)} источника."
        ))
