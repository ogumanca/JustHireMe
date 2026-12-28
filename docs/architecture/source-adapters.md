# Source Adapter Contract

Source adapters turn external job sources into normalized lead dictionaries. A good adapter is boring, deterministic, and easy to test.

## Normalized Lead Fields

Required:

- `title`: role title
- `company`: company or source owner
- `url`: canonical apply/source URL
- `platform`: stable source id, such as `greenhouse`, `lever`, `hn_hiring`
- `description`: useful job text for ranking/customization

Recommended:

- `posted_date`: visible source date when available
- `location`: remote/location text
- `tech_stack`: list of detected technologies
- `signal_score`: source-level quality score
- `signal_reason`: short explanation of source signal
- `signal_tags`: source tags
- `source_meta`: source-specific metadata

## Quality Gate

Before saving, leads should pass `discovery.quality_gate.evaluate_lead_quality`.

The gate rejects or down-ranks:

- missing URLs
- thin scraped rows
- stale jobs
- senior-only jobs in beginner-focused feeds
- spam, unpaid, or low-trust postings
- missing company/context signals

Saved leads should keep `source_meta.lead_quality_score` and `source_meta.lead_quality_reason` so users and contributors can understand why the lead was shown.

## New Source Checklist

- [ ] Adapter returns normalized fields.
- [ ] URLs are canonical and dedupable.
- [ ] Dates are parsed or passed through.
- [ ] No credentials are required for basic tests.
- [ ] At least one good fixture passes.
- [ ] At least one noisy fixture is filtered.
- [ ] README or settings docs explain how to enable the source.

Prefer direct ATS/company APIs over broad search result scraping. Use broad search only as a fallback.

## Desktop custom connectors with paginated JSON

The desktop scout can read the newest fully remote jobs from FreshRemoteRoles.
Enable custom connectors and add this entry to the JSON array in settings.

```json
[
  {
    "name": "FreshRemoteRoles",
    "url": "https://freshremoteroles.com/api/v1/jobs",
    "params": {"include": "description"},
    "items_path": "jobs",
    "next_path": "next",
    "max_items": 150,
    "fields": {"posted_date": "published_at", "budget": "salary.label"}
  }
]
```

The [Jobs API](https://freshremoteroles.com/developers/api) returns plain text
and a listing URL. The date describes first publication on this board. No key is required.
For a lightweight alternative add `https://freshremoteroles.com/feeds/jobs.xml`
as a normal RSS target. Pick one source to avoid duplicate work.

Without `next_path`, a connector still reads one page. With it, this field points
to a root-relative next URL on the same endpoint. Only the query may change.
The scout follows these links at 2.1 second intervals until null or an absent link,
up to ten pages or the configured max_items per scan, whichever comes first.
The default is 60 input rows. Paginated sources accept 1 to 300. Redirects are disabled in this mode.
HTTP errors including a stale snapshot discard the batch. A later scan starts
at page one. This is a bounded discovery sample, not a catalog mirror.
The website's direct-employer collector is unaffected.
