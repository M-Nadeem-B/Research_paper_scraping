**Project Scrapers — Quick README**

- **Purpose:** Brief overview of the three scraper scripts in this folder.

**Files**
- **`Scopus_scraper.py`**: Uses the Scopus API to retrieve search results programmatically.
- **`Scrape_googleScholar.py`**: (new) Uses Selenium to scrape Google Scholar search results.
- **`pub_med_scraper.py`**: (new) Uses the PubMed API and/or Selenium to collect results from PubMed.

**What was done**
- Scraped data from major research paper databases using both API and Selenium methods.
- Applied simple inclusion criteria by searching titles and prioritizing recent papers.

**Usage**
- Configure API keys where required (e.g., Scopus, PubMed) inside the respective script.
- Install required packages (example):

```
python -m pip install pandas requests selenium undetected-chromedriver
```

- Run the desired scraper script from this folder. Each script saves extracted records to a CSV file in the same directory.

**Notes & Recommendations**
- Respect each provider's terms of service and rate limits. Use API access when available to avoid scraping restrictions.
- When using Selenium, be prepared to solve CAPTCHAs or adjust automation settings.
- For reproducible runs, pin package versions in a `requirements.txt`.

**Contact**
- For questions about filtering/inclusion criteria or to add date-range splitting, open an issue or message the script author.
