# JGLO fixed US research universe

The 46 lines in `universe.txt` are individual share listings from the United States filter of the [JGLO holdings page](https://abc-invest.com/fund/JGLO/holdings) for July 31, 2026. The fund's [official filing](https://www.sec.gov/Archives/edgar/data/1485894/000207169126023540/xslFormNPORT-P_X01/primary_doc.xml) is the source for holdings. The money market share class was excluded. This watchlist stays fixed when the fund rebalances. An issuer's domicile and its trading venue are separate attributes.

`watchlist.json` records the SEC ticker-map and universe digests, issuer CIKs and the share-class exceptions. `ir.json` lists issuer sources to try. Successful resolution of a hostname does not establish disclosure coverage.

## One current-day research run

Run from the project root. Use a new output directory for each observation. The commands use the existing US cash distribution discovery, rate limits, robots policy and dividend-table parser. They leave the closed-day monitor and its publication journal untouched. No recurring job or model API call is started.

```sh
DAY=2026-12-03
OUT=runs/model-local/jglo-us-46/20261203-intraday
python3 tools/scan_jglo.py sec --day "$DAY" --out "$OUT"
python3 tools/scan_jglo.py vendor --day "$DAY" --out "$OUT"
python3 tools/scan_jglo.py ir --day "$DAY" --out "$OUT"
python3 tools/scan_jglo.py prior --day "$DAY" --out "$OUT"
python3 tools/scan_jglo.py proxy --day "$DAY" --out "$OUT"
```

The proxy phase reads the SEC indexes previously captured in the same directory. To resume an interrupted phase, use the same output directory and add `--resume`. Use a new directory to refresh a source that has already returned a gap. The evidence phase can capture issuer copies for events that already have reviewed dates and official URLs in that day's report.

## December 3 evidence package

The tracked report in `reports/jglo-us-46/2026-12-03` contains the individual attempts, timestamps, candidate dispositions, public links, identified source hashes, and the independent same-snapshot date-column checks. `governance.json` separates the three issuer schedules from the formal cash-dividend gate. `web-checks.json` records the supplementary public-page checks. Full captured bytes are retained locally in the run's snapshots directory. The Excel workbook is in `outputs/jglo-46-20261203`.

Rebuild the machine summary from existing local snapshots with `python3 reports/jglo-us-46/2026-12-03/build_run.py`. The rendering script uses the bundled artifact-tool runtime. This package describes one observation. A later date or a later observation needs fresh source checks, event review and its own results.
