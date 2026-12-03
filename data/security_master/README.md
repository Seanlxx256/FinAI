# US security identity inputs

The research runner needs a ticker, an as-of date and a bounded lookback. The files here resolve identities and official navigation starting points. Neither file contains corporate action dates, amounts or links to individual announcements.

| File | Content | Maintenance |
|---|---|---|
| `us-identities.json` | Unique ticker-to-CIK mappings from the [SEC ticker directory](https://www.sec.gov/files/company_tickers.json). Includes the source URL, capture time and SHA-256. | Refresh from an authorized capture. Review ticker reuse, duplicates and share-class aliases. A mismatch with an available SEC submissions record quarantines the case. |
| `us-official-origins.json` | Previously reviewed official homepages or standing disclosure directories; each entry identifies the registry it came from. | Approve ownership and access of a new origin before enrollment. A missing domain remains a coverage gap. Do not add a release found in an evaluation answer. |

These registries are point-in-time inputs. A listed origin can move or stop allowing collection. Each run records the effective registry and its fingerprint. With no enrolled origin, the project can still try EDGAR and must disclose whichever evidence remains inaccessible.
