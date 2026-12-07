"""Read-only Wagtail conversion demo for GitHub issue 14715."""

import json
import os
from html import escape
from secrets import token_urlsafe
from unittest.mock import patch

from django.conf import settings

settings.configure(
    SECRET_KEY=os.environ.get("SECRET_KEY") or token_urlsafe(48),
    DEBUG=False,
    ROOT_URLCONF=__name__,
    ALLOWED_HOSTS=[
        "localhost", "127.0.0.1", "testserver",
        *([os.environ["RENDER_EXTERNAL_HOSTNAME"]] if os.environ.get("RENDER_EXTERNAL_HOSTNAME") else []),
    ],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    INSTALLED_APPS=[
        "wagtail.contrib.forms", "wagtail.contrib.redirects", "wagtail.embeds",
        "wagtail.sites", "wagtail.users", "wagtail.snippets", "wagtail.documents",
        "wagtail.images", "wagtail.search", "wagtail.admin", "wagtail",
        "modelcluster", "taggit", "django.contrib.admin", "django.contrib.auth",
        "django.contrib.contenttypes", "django.contrib.sessions",
        "django.contrib.messages", "django.contrib.staticfiles",
    ],
    MIDDLEWARE=["django.middleware.security.SecurityMiddleware", "django.middleware.clickjacking.XFrameOptionsMiddleware"],
    STATIC_URL="/static/",
    WAGTAILADMIN_BASE_URL=os.environ.get("RENDER_EXTERNAL_URL", "http://localhost:8000"),
    DEFAULT_AUTO_FIELD="django.db.models.AutoField",
)

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()

from django.core.management import call_command
from django.db import connection
from django.http import Http404, HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import path
from wagtail.admin.rich_text.converters.contentstate import ContentstateConverter
from wagtail.admin.rich_text.converters.markdown_db import MarkdownConverter
from wagtail.models import Page, Site


def run_converters():
    call_command("migrate", verbosity=0, interactive=False, skip_checks=True)
    homepage = Page.objects.get(depth=2)
    pages = [
        homepage.add_child(instance=Page(title=title, slug=title.lower()))
        for title in ("About", "News", "Contact", "Help")
    ]
    contentstate = ContentstateConverter(features=["link"])
    markdown = MarkdownConverter(features=["link"])
    results = {}
    with patch.object(Site, "get_site_root_paths", return_value=Site.get_site_root_paths()):
        for count in (1, 4):
            links = " ".join(
                f'<a linktype="page" id="{page.pk}">{page.title}</a>'
                for page in pages[:count]
            )
            with CaptureQueriesContext(connection) as editor_queries:
                document = json.loads(contentstate.from_database_format(f"<p>{links}</p>"))
            with CaptureQueriesContext(connection) as markdown_queries:
                output = markdown.from_database_format(f"<p>{links}</p>", resolved=True)
            results[count] = (
                len(editor_queries),
                len(markdown_queries),
                output.strip(),
                [entry["data"] for entry in document["entityMap"].values()],
            )
    return results


def demo(request):
    count = 1 if request.GET.get("links") == "1" else 4
    editor, markdown, output, metadata = results[count]
    baseline = {1: 2, 4: 8}[count]
    return HttpResponse(f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wagtail Rich Text Demo</title>
<style>
body{{margin:auto;padding:4rem 1.2rem;max-width:48rem;font:1.05rem/1.55 system-ui;color:#14272b;background:#f1faf7}}
h1{{line-height:1.12;font-size:clamp(2rem,7vw,3.4rem);margin:.25em 0}}
a{{color:#006755}} table{{width:100%;border-collapse:collapse;background:white}}
th,td{{padding:.65em;text-align:left;border-bottom:1px solid #c6dfd7}}
pre{{overflow:auto;padding:1rem;background:#e1f2ed;border-radius:.4rem;font-size:.9rem}}
button,select{{font:inherit;padding:.3em .6em}} form{{margin:1.5em 0}}
</style>
<main>
<p>Akshita Katiyar · Wagtail contribution</p>
<h1>Batching rich-text link lookups</h1>
<p>See how Wagtail resolves internal links for its editor and Markdown output.
The page runs the updated converters on sample content at startup.</p>
<form action="/" method="get"><label for="links">Internal links</label>
<select id="links" name="links"><option value="1" {"selected" if count == 1 else ""}>1</option>
<option value="4" {"selected" if count == 4 else ""}>4</option></select>
<button type="submit">Show result</button></form>
<table><caption>Database queries for {count} {"link" if count == 1 else "links"}</caption>
<tr><th scope="col">Converter</th><th scope="col">Before</th><th scope="col">After</th></tr>
<tr><th scope="row">ContentState</th><td>{baseline}</td><td>{editor}</td></tr>
<tr><th scope="row">Resolved Markdown</th><td>{baseline}</td><td>{markdown}</td></tr></table>
<p>The baseline was measured on the parent commit using the same fixture.
Both measurements hold the site-root lookup constant.</p>
<h2>Resolved Markdown</h2><pre>{escape(output)}</pre>
<h2>ContentState link metadata</h2><pre>{escape(json.dumps(metadata, indent=2))}</pre>
<p><a href="https://github.com/wagtail/wagtail/issues/14715">GitHub issue #14715</a>
· <a href="https://github.com/Akshitaa29-web/wagtail/commit/fb5386267d2cebed031db0ec1274cc43488047ed">Contribution commit</a></p>
</main></html>""")


def sample_page(request, slug):
    if slug not in {"about/", "news/", "contact/", "help/"}:
        raise Http404
    title = slug.rstrip("/").title()
    return HttpResponse(
        f'<!doctype html><title>{title}</title><h1>{title}</h1>'
        '<p>Sample page for the Wagtail link demo.</p><a href="/">Back to the demo</a>'
    )


urlpatterns = [
    path("", demo),
    path("<path:slug>", sample_page, name="wagtail_serve"),
]
results = run_converters()
