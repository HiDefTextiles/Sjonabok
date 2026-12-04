"""Shared HÍ header and footer for the dataset docs pages, matching the
Sjónabók gallery and Sjónabókarstafróf (Sites menu, credit sentence, Report an
issue and the HiDef Textiles icons). Keep the menu in step with
chrome/sites-menu.yml in HiDefTextiles/hidefTextiles.github.io.
No search box (one static page each) and no cookie links (no analytics here)."""

from html import escape

LOGO = "hi_named_logo-en.svg"

SITES = (
    ("Sjónabók gallery", "https://sjonabok.github.io/"),
    ("Sjónabókarstafróf (fonts)", "https://sjonabok.github.io/stafrof/"),
    None,
    ("HiDef textíll (main site, Icelandic)", "https://hideftextiles.github.io/"),
)

ICONS = {
    "Instagram": ("https://www.instagram.com/hideftextiles/",
                  "M8 0C5.83 0 5.56.01 4.7.05 2.1.17.17 2.1.05 4.7.01 5.56 0 5.83 0 8s.01 2.44.05 3.3c.12 2.6 2.05 4.53 4.65 4.65.86.04 1.13.05 3.3.05s2.44-.01 3.3-.05c2.6-.12 4.53-2.05 4.65-4.65.04-.86.05-1.13.05-3.3s-.01-2.44-.05-3.3C15.83 2.1 13.9.17 11.3.05 10.44.01 10.17 0 8 0m0 1.44c2.14 0 2.39.01 3.23.05 1.92.09 2.82 1 2.91 2.91.04.84.05 1.09.05 3.23s-.01 2.39-.05 3.23c-.09 1.91-.99 2.82-2.91 2.91-.84.04-1.09.05-3.23.05s-2.39-.01-3.23-.05c-1.92-.09-2.82-1-2.91-2.91C1.45 10.39 1.44 10.14 1.44 8s.01-2.39.05-3.23c.09-1.92 1-2.82 2.91-2.91.84-.04 1.09-.05 3.23-.05M8 3.9a4.1 4.1 0 1 0 0 8.2 4.1 4.1 0 0 0 0-8.2m0 6.77a2.67 2.67 0 1 1 0-5.34 2.67 2.67 0 0 1 0 5.34m4.27-7.9a.96.96 0 1 0 0 1.92.96.96 0 0 0 0-1.92"),
    "Facebook": ("https://www.facebook.com/profile.php?id=61561112782546",
                 "M16 8.05C16 3.6 12.42 0 8 0S0 3.6 0 8.05c0 4.02 2.93 7.35 6.75 7.95v-5.62H4.72V8.05h2.03V6.27c0-2.01 1.2-3.13 3.02-3.13.88 0 1.8.16 1.8.16v1.98h-1.01c-1 0-1.31.62-1.31 1.26v1.51h2.22l-.35 2.33H9.25V16C13.07 15.4 16 12.07 16 8.05"),
    "GitHub": (None,
               "M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8"),
}


def header():
    items = []
    for site in SITES:
        if site is None:
            continue
        label, href = site
        sep = ' class="sep"' if SITES[SITES.index(site) - 1] is None else ""
        items.append(f'<li{sep}><a href="{href}">{escape(label)}</a></li>')
    return f"""<header class="site-header">
    <a class="brand" href="https://sjonabok.github.io/"><img src="{LOGO}" alt="University of Iceland"></a>
    <nav class="site-nav" aria-label="Site">
      <a href="https://sjonabok.github.io/">Sjónabók gallery</a>
      <a href="https://sjonabok.github.io/references.html">References</a>
    </nav>
    <details class="sites">
      <summary>Sites</summary>
      <ul>
        {chr(10).join(items)}
      </ul>
    </details>
  </header>"""


def footer(credit, repository):
    """credit: HTML for what the patterns are, e.g. 'Patterns from <i>Title</i> (Place, 1597)'."""
    links = [f'<a href="{escape(repository, quote=True)}/issues/new">Report an issue</a>']
    for name, (href, path) in ICONS.items():
        href = href or repository
        links.append(f'<a class="icon" href="{escape(href, quote=True)}" aria-label="{name}">'
                     f'<svg viewBox="0 0 16 16" aria-hidden="true"><path d="{path}"/></svg></a>')
    return f"""<footer class="site-footer">
    <p>{credit}. Charts by Helga Ingimundardóttir, Háskóli Íslands
      (<a href="https://hideftextiles.github.io/">HiDef Textiles</a>),
      <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</p>
    <nav aria-label="Footer">
      {(chr(10) + '      ').join(links)}
    </nav>
  </footer>"""
