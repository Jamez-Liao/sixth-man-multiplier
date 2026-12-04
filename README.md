# The Sixth Man Multiplier

**Live Dashboard:** [Open the live app](https://sixth-man-multiplier.streamlit.app)
Open `dashboard/index.html` for the offline candidate board. It includes the validated aggregate data for private team review. The same page also runs inside Streamlit. From this directory, run `python -m pip install -r requirements.txt` and `python -m streamlit run app.py`.

Team selects the candidate pool and page palette. Focus player or a table row inspects one team spell. Basic Net, Same Four Net and Adjusted Net switch the highlighted column, descending sort, player components, joint interval and exposure table together. Board overview gives an interval summary for the visible candidates. Reset returns to All Teams, Adjusted Net, All Candidates and Bobby Portis.

## Data and display

Rebuild with `python build_dashboard.py`. The builder checks the Overall rows against the context export and joins the overall model comparison by team, player and model. An alternate validated export directory can be supplied with `--data`.

- Basic uses eligible offensive and defensive possessions. Overall has a delivered provisional two-way sample flag. Score-band Basic estimates have a joint interval and possession counts, but the export supplies no band-specific qualification or game counts. The sample filter is unavailable for that combination.
- Same Four uses the independent M1 record for Overall, including both components and both sets of matched counts. Within a single score band the source verifies that conditional M1 and M2 use the same matches. The builder checks the M1 net and interval against that documented equivalence.
- Adjusted uses the guarded M2 net. Matched comparisons show the net when the two-sided sample flag passes and an interval is available. Source-suppressed estimates display a dash.
- The delivered evidence status and direction apply to M2. Supported Signals includes both directions and uses the source’s directional labels, including Limited Evidence where present. Advanced status checkboxes match any selected label. The separate sample checkbox uses the current model and context. Filters select rows from the published estimates.
- Basic and Adjusted ranks use the same visible pool with both estimates available. Both use unrounded values, descending, with competition ranks for ties. A rank line requires at least two comparable candidates. Insights use deterministic comparisons of the selected stage, the delivered components and the interval.

## Browser verification

With Node, Playwright, Chromium and Python available, run `node tests/browser.cjs` from this directory. The check compares the rendered values and exposure counts against the CSV exports. Set `CHROMIUM_PATH` or `PYTHON` to use specific local executables. With Streamlit running locally, `node tests/browser.cjs preview http://127.0.0.1:8501` also exercises its embedded board and captures the review screenshots.

## Visual assets

All team display names and illustrative colors live in `ui/team_themes.js`. Layout and court geometry live in `ui/template.html` and `ui/dashboard.css`. The player mark is made from initials. Barlow Condensed is bundled under the SIL Open Font License in `ui/fonts/OFL.txt`. The offline page embeds the font and license. The generated HTML is covered by the same event-derived data publication decision as the private analysis exports.
