# mubi2letterboxd

Copy your MUBI ratings and reviews to Letterboxd with the same star ratings, logged in order from oldest to newest.

Letterboxd has no public API for adding ratings, so the script builds a CSV in [Letterboxd's import format](https://letterboxd.com/about/importing-data/). You upload that file once, and Letterboxd adds every film.

## Requirements

- Python 3.8 or newer
- No third-party packages. Installing `certifi` is optional (see Troubleshooting).

## Usage

```bash
python3 mubi2letterboxd.py
```

The script asks for your MUBI user ID. Open your MUBI profile in a browser. Your ID is the number in the address bar, e.g. `mubi.com/users/1234567`. You can paste the number or the whole URL.

The script then downloads all your ratings and reviews and writes `letterboxd_import.csv`. To include only films you wrote a review for, use `--only-reviews` (see below).

### Import into Letterboxd

1. Go to <https://letterboxd.com/import/>.
2. Upload `letterboxd_import.csv`.
3. Check the matched films. Fix any wrong matches, then confirm the import.

## Command-line options

| Option | What it does |
|---|---|
| `--user ID` | MUBI user ID or profile URL. Skips the questions. |
| `--only-reviews` | Only include films with review text |
| `--no-dates` | Don't create diary entries; import only the rating and review |
| `--country XX` | Country code sent to MUBI (default `DE`) |
| `--chunk N` | Split the output into files of N rows |
| `-o FILE` | Output file name (default `letterboxd_import.csv`) |
| `--save-raw FILE` | Also save the raw MUBI data as JSON |
| `--json FILE` | Read a saved MUBI JSON file instead of calling the API |

Example:

```bash
python3 mubi2letterboxd.py --user 1234567 --only-reviews -o my_reviews.csv
```

## How it works

- Ratings come from MUBI's unofficial web API (`api.mubi.com/v4/users/{id}/ratings`).
- MUBI's 1–5 stars carry over unchanged to Letterboxd.
- Each film is logged as a diary entry dated when you rated it, so your Letterboxd diary follows the same order as your MUBI history.
- Line breaks in reviews are kept.

## Limitations

- **Dates may be off.** If MUBI's data doesn't include a creation date, the script uses the "last updated" date instead. That date also changes when you edit a rating or someone likes your review. If the dates look wrong, run with `--no-dates`.
- **Unofficial API.** MUBI can change or block it at any time.
- **Film matching.** Letterboxd matches films by title, year and director. Check the import preview before you confirm.

## Troubleshooting

**`CERTIFICATE_VERIFY_FAILED`**

The script automatically retries with `certifi` (if installed) and, on macOS, with your Keychain certificates. If it still fails:

- Run `pip install certifi`.
- On macOS with a python.org install, run `Install Certificates.command` from your Python folder in Applications.
- Pause your VPN or web-filtering software while the script runs.

**The API is blocked**

1. Open your MUBI ratings page with your browser's DevTools open, on the Network tab.
2. Find the `ratings` request and save its JSON response.
3. Run `python3 mubi2letterboxd.py --json ratings.json`.

## Disclaimer

This project isn't affiliated with MUBI or Letterboxd. Use it for your own data only.
