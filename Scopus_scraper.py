import requests
import pandas as pd
import time

# --- CONFIGURATION ---
# 🔴 PASTE YOUR SCOPUS API KEY HERE 🔴
API_KEY = "e14d2def0a2b99ff535379109bd9dfeb"

# Base URL for Scopus Search API
BASE_URL = "https://api.elsevier.com/content/search/scopus"

def search_scopus_api(query, start_index=0, count=25):
    """
    Sends a request to the Scopus Search API.
    """
    headers = {
        "X-ELS-APIKey": API_KEY,
        "Accept": "application/json"
    }
    
    params = {
        "query": query,
        "count": count,
        "start": start_index,
        # 'view': 'STANDARD' gives basic metadata including title, source, doi
        "view": "STANDARD" 
    }

    try:
        response = requests.get(BASE_URL, headers=headers, params=params)
        
        if response.status_code == 200:
            return response.json()
        elif response.status_code == 401:
            print("❌ Authentication failed. Please check your API Key.")
            return None
        elif response.status_code == 400:
            # Scopus may return structured JSON explaining the invalid input or limits
            try:
                err = response.json()
                # look for service-error -> status -> statusText
                sev = err.get('service-error', {})
                status = sev.get('status', {})
                msg = status.get('statusText') or err.get('message') or response.text
                print(f"⚠️ Error 400: {msg}")
            except Exception:
                print(f"⚠️ Error 400: {response.text}")
            return None
        elif response.status_code == 429:
            print("❌ Quota exceeded. You have made too many requests.")
            return None
        else:
            print(f"⚠️ Error {response.status_code}: {response.text}")
            return None
            
    except Exception as e:
        print(f"⚠️ Connection error: {e}")
        return None

def extract_paper_data(entry, query_category):
    """
    Parses a single result entry from Scopus JSON to extract relevant fields.
    """
    # 1. Title
    title = entry.get('dc:title', 'N/A')

    # 2. Authors (Scopus Search API typically gives the 'creator' or first author)
    # For full author lists, one usually needs the Abstract API, but this is sufficient for screening.
    authors = entry.get('dc:creator', 'N/A')

    # 3. Source / Journal
    source = entry.get('prism:publicationName', 'N/A')

    # 4. DOI & Links
    doi = entry.get('prism:doi', '')
    
    # Construct a clickable link (DOI is preferred, otherwise use Scopus link)
    if doi:
        link = f"https://doi.org/{doi}"
    else:
        # Fallback to the Scopus web view link
        link_entry = next((item for item in entry.get('link', []) if item['@ref'] == 'scopus'), None)
        link = link_entry['@href'] if link_entry else 'N/A'

    return {
        "Query Category": query_category,
        "Title": title,
        "First Author": authors, # Search API often emphasizes the primary creator
        "Source/Journal": source,
        "DOI": doi,
        "Link": link,
        "Date": entry.get('prism:coverDate', 'N/A')
    }

def main(max_per_query=None, per_page=25, retry_limit=4):
    """
    Paginate through Scopus results per query until totalResults or max_per_query is reached.
    - max_per_query: optional cap per query (None => fetch all available)
    - per_page: requested items per API call (API may cap this)
    """
    if API_KEY == "YOUR_SC_OPUS_API_KEY_HERE":
        print("⚠️ Please paste your Scopus API Key into API_KEY")
        return

    search_queries = [
        'TITLE-ABS-KEY(("Artificial Intelligence" OR "Machine Learning") AND ("Clinical Pharmacy Practice" OR "Hospital Pharmacy") AND ("Patient Safety" OR "Medication Error Prevention"))',
        'TITLE-ABS-KEY(("Automation in Pharmacy" OR "Drug Utilisation Review") AND "Machine Learning" AND "Hospital")',
        'TITLE-ABS-KEY(("Future of Clinical Pharmacy" OR "Evolving Pharmacist Role") AND ("AI Driven Healthcare" OR "Medication Therapy Management"))'
    ]

    all_results = []
    print("--- Starting paginated Scopus search ---")

    for query in search_queries:
        print(f"\nQuery: {query[:80]}...")
        # initial call to learn totalResults and itemsPerPage
        first = search_scopus_api(query, start_index=0, count=per_page)
        if not first or 'search-results' not in first:
            print("  -> initial request failed or no results.")
            continue

        total_found = int(first['search-results'].get('opensearch:totalResults', 0))
        items_per_page = int(first['search-results'].get('opensearch:itemsPerPage', per_page))
        to_fetch = total_found if max_per_query is None else min(total_found, max_per_query)
        print(f"  -> total found: {total_found}, will fetch up to: {to_fetch} (page size {items_per_page})")

        # iterate pages
        start = 0
        while start < to_fetch:
            attempt = 0
            page = None
            while attempt <= retry_limit:
                page = search_scopus_api(query, start_index=start, count=items_per_page)
                if page is None:
                    attempt += 1
                    wait = min(60, 2 ** attempt)
                    print(f"   -> page start={start} failed, retry {attempt}/{retry_limit} after {wait}s")
                    time.sleep(wait)
                    continue
                break

            if not page or 'search-results' not in page:
                print(f"   -> no page data at start={start}, stopping pagination for this query.")
                break

            entries = page['search-results'].get('entry', [])
            if not entries:
                print(f"   -> no entries at start={start}, breaking.")
                break

            for entry in entries:
                if 'error' in entry:
                    continue
                parsed = extract_paper_data(entry, query)
                all_results.append(parsed)

            start += items_per_page
            # polite pause (adjust if you have higher quota)
            time.sleep(1)

            # stop early if per-query cap reached
            if max_per_query and len([r for r in all_results if r["Query Category"] == query]) >= max_per_query:
                break

        print(f"  -> collected so far (raw): {len(all_results)}")

    # --- save and dedupe ---
    if all_results:
        df = pd.DataFrame(all_results)
        raw = len(df)
        if 'DOI' in df.columns:
            df['DOI'] = df['DOI'].replace('', pd.NA)
            df.drop_duplicates(subset=['DOI'], keep='first', inplace=True)
            df.drop_duplicates(subset=['Title'], keep='first', inplace=True)
        else:
            df.drop_duplicates(subset=['Title'], keep='first', inplace=True)

        final = len(df)
        out = "scopus_papers.csv"
        df.to_csv(out, index=False)
        print("\n" + "="*40)
        print(f"✅ Raw results: {raw}")
        print(f"✅ Unique papers saved: {final}")
        print(f"✅ File: {out}")
        print("="*40)
    else:
        print("❌ No results collected. Check API key, quota or query syntax.")

def save_partial(results, filename="scopus_papers_partial.csv"):
    import pandas as pd
    if results:
        pd.DataFrame(results).drop_duplicates(subset=['DOI','Title'], keep='first').to_csv(filename, index=False)
        print(f"Saved partial results: {len(results)} -> {filename}")

if __name__ == "__main__":
    # Use a conservative page size compatible with most service levels
    # Reduce `max_per_query` or split queries if you have a low-tier quota.
    main(max_per_query=1000, per_page=25, retry_limit=6)