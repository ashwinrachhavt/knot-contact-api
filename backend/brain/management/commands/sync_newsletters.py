from django.core.management.base import BaseCommand, CommandError

from brain.composio_client import ComposioError
from brain.newsletters import run_daily_newsletter_sync


class Command(BaseCommand):
    help = (
        "Fetch newsletters through Composio, apply curation rules, record matching "
        "issues, and write the dated digest page in the wiki."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--query",
            default=None,
            help="Gmail query override for the fetch (defaults to the newsletter query).",
        )
        parser.add_argument(
            "--max-results",
            type=int,
            default=10,
            help="How many messages to fetch (1-50, default 10).",
        )

    def handle(self, *args, **options):
        max_results = max(1, min(int(options["max_results"] or 10), 50))
        try:
            result = run_daily_newsletter_sync(
                query=options["query"] or None,
                max_results=max_results,
                trigger="command",
            )
        except ComposioError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Fetched {result['fetched']} newsletter(s): "
                f"{result['recorded']} recorded, "
                f"{result['rule_dismissed']} dismissed by rules."
            )
        )
        digest = result.get("digest")
        if digest:
            self.stdout.write(f"Digest page: {digest['title']} ({digest['slug']})")
        else:
            self.stdout.write("No new newsletters recorded; no digest page written.")
