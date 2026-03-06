from Bio import Entrez
import pandas as pd
import time
import math
from urllib.error import HTTPError
import os
import tempfile
from datetime import datetime

# --- CONFIGURATION ---
# 1. NCBI requires an email address so they can contact you if your script causes issues.
#    Please replace this with your actual email.
Entrez.email = "ipsdpm21056@jsmu.edu.pk" 

# 2. (Optional) If you have an NCBI API Key, put it here to increase speed (10 req/sec).
#    If you don't have one, leave it as None (limit is 3 req/sec).
Entrez.api_key = None 

# determine polite delay based on whether an API key is set
RATE_DELAY = 0.1 if Entrez.api_key else 0.34  # ~10/sec with key, ~3/sec without

def search_pubmed(query, max_results=25):
    """
    Searches PubMed for a query and returns a list of PubMed IDs (PMIDs).
    """
    try:
        handle = Entrez.esearch(db="pubmed", term=query, retmax=max_results)
        record = Entrez.read(handle)
        handle.close()
        return record["IdList"]
    except Exception as e:
        print(f"⚠️ Error searching PubMed: {e}")
        return []

def fetch_details(id_list):
    """
    Fetches full paper details given a list of PMIDs.
    """
    if not id_list:
        return []
    
    ids = ",".join(id_list)
    try:
        # efetch gets the full records
        handle = Entrez.efetch(db="pubmed", id=ids, retmode="xml")
        records = Entrez.read(handle)
        handle.close()
        return records['PubmedArticle']
    except Exception as e:
        print(f"⚠️ Error fetching details: {e}")
        return []

def extract_paper_data(article, query_category):
    """
    Parses a single PubMed XML article to extract relevant fields.
    """
    try:
        medline = article['MedlineCitation']['Article']
        
        # 1. Title
        title = medline.get('ArticleTitle', 'N/A')
        
        # 2. Authors (Combine first few authors)
        author_list = medline.get('AuthorList', [])
        if author_list:
            authors = ", ".join([f"{a.get('LastName', '')} {a.get('Initials', '')}" for a in author_list[:3]])
            if len(author_list) > 3:
                authors += " et al."
        else:
            authors = "N/A"

        # 3. Source / Journal
        source = medline.get('Journal', {}).get('Title', 'N/A')
        
        # 4. DOI & Link
        doi = "N/A"
        # IDs are often stored in 'ELocationID' or the PubmedData section
        for eloc in medline.get('ELocationID', []):
            if eloc.attributes.get('EIdType') == 'doi':
                doi = str(eloc)
                break
        
        # Fallback: check PubmedData for DOI if not in Article section
        if doi == "N/A":
            article_ids = article.get('PubmedData', {}).get('ArticleIdList', [])
            for item in article_ids:
                if item.attributes.get('IdType') == 'doi':
                    doi = str(item)
                    break
        
        link = f"https://doi.org/{doi}" if doi != "N/A" else f"https://pubmed.ncbi.nlm.nih.gov/{article['MedlineCitation']['PMID']}/"

        return {
            "Query Category": query_category,
            "Title": title,
            "Authors": authors,
            "Source/Journal": source,
            "DOI": doi,
            "Link": link
        }
    except Exception as e:
        print(f"Error parsing article: {e}")
        return None

def search_pubmed_history(query):
    """
    Uses usehistory='y' to let NCBI store the resultset server-side.
    Returns a dict with count, webenv and query_key
    """
    try:
        handle = Entrez.esearch(db="pubmed", term=query, usehistory="y", retmax=0)
        record = Entrez.read(handle)
        handle.close()
        return {
            "count": int(record.get("Count", 0)),
            "webenv": record.get("WebEnv"),
            "query_key": record.get("QueryKey")
        }
    except Exception as e:
        print(f"⚠️ Error searching PubMed (history): {e}")
        return {"count": 0, "webenv": None, "query_key": None}

def fetch_details_history(webenv, query_key, total_count, batch_size=200):
    """
    Fetches the full records from a stored history result in batches.
    Respects polite delay and retries on transient errors.
    """
    if not webenv or not query_key or total_count == 0:
        return []

    records = []
    for start in range(0, total_count, batch_size):
        attempt = 0
        while True:
            try:
                handle = Entrez.efetch(
                    db="pubmed",
                    rettype="xml",
                    retmode="xml",
                    retstart=start,
                    retmax=batch_size,
                    webenv=webenv,
                    query_key=query_key
                )
                batch = Entrez.read(handle).get('PubmedArticle', [])
                handle.close()
                records.extend(batch)
                time.sleep(RATE_DELAY)  # polite pause
                break
            except HTTPError as he:
                # 429 or other server-side rate issues -> backoff
                attempt += 1
                wait = min(60, (2 ** attempt) * RATE_DELAY)
                print(f"HTTPError fetching batch start={start}: {he}. retrying in {wait:.1f}s (attempt {attempt})")
                time.sleep(wait)
                if attempt >= 6:
                    print("Too many retries, skipping this batch.")
                    break
            except Exception as e:
                attempt += 1
                wait = min(60, (2 ** attempt) * RATE_DELAY)
                print(f"Error fetching batch start={start}: {e}. retrying in {wait:.1f}s")
                time.sleep(wait)
                if attempt >= 6:
                    print("Too many retries, skipping this batch.")
                    break

    return records

def main(target_total=300, per_query_limit=500, batch_size=200):
    # Set your real email and optional API key above. If you have an API key, set Entrez.api_key = "YOUR_KEY"
    if Entrez.email == "your.email@example.com":
        print("⚠️ Please edit the script and add your actual email address to 'Entrez.email'!")
        return

    # PubMed supports Boolean queries directly
    search_queries = [
        # Core application/Impacts
        '("Artificial Intelligence" OR "Machine Learning") AND ("Clinical Pharmacy Practice" OR "Hospital Pharmacy") AND ("Patient Safety" OR "Medication Error Prevention")',
        
        # Operational/Process Innovations
        '("Automation in Pharmacy" OR "Drug Utilisation Review") AND "Machine Learning" AND "Hospital"',
        
        # Future/Professional Role
        '("Future of Clinical Pharmacy" OR "Evolving Pharmacist Role") AND ("AI Driven Healthcare" OR "Medication Therapy Management")'
    ]

    collected = {}
    all_data = []

    print(f"--- Starting PubMed Search (target {target_total} unique papers) ---")

    for query in search_queries:
        if len(collected) >= target_total:
            break

        print(f"\nSearching (history): {query[:80]}...")
        res = search_pubmed_history(query)
        total = res.get("count", 0)
        if total == 0:
            print("  -> no results for this query")
            continue

        to_fetch = min(total, per_query_limit)
        print(f"  -> {total} total results on server, fetching up to {to_fetch}...")

        articles = fetch_details_history(res['webenv'], res['query_key'], to_fetch, batch_size=batch_size)

        for art in articles:
            data = extract_paper_data(art, query)
            if not data:
                continue
            title = data.get("Title", "").strip()
            if not title:
                continue
            if title in collected:
                continue
            collected[title] = True
            all_data.append(data)

            if len(collected) >= target_total:
                break

        print(f"  -> collected so far: {len(collected)}")
        # polite pause between queries
        time.sleep(RATE_DELAY * 3)

    # final dedupe already done, save results
    # Always attempt to save whatever we collected (can be empty)
    df = pd.DataFrame(all_data)
    base_name = "pubmed_papers"
    timestamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    tried_paths = []

    # candidate save locations (current dir first)
    candidates = [
        os.path.join(os.getcwd(), f"{base_name}.csv"),
        os.path.join(os.path.expanduser("~/Desktop"), f"{base_name}_{timestamp}.csv"),
        os.path.join(tempfile.gettempdir(), f"{base_name}_{timestamp}.csv"),
        os.path.join(os.path.expanduser("~/Documents"), f"{base_name}_{timestamp}.csv"),
    ]

    saved = False
    last_exc = None
    for path in candidates:
        try:
            # ensure folder exists
            os.makedirs(os.path.dirname(path), exist_ok=True)
            df.to_csv(path, index=False)
            print("\n" + "="*50)
            print(f"✅ Success! Collected {len(df)} unique papers.")
            print(f"✅ File saved as: {path}")
            print("="*50)
            saved = True
            break
        except PermissionError as pe:
            print(f"Permission denied when writing to {path}: {pe}")
            tried_paths.append((path, str(pe)))
            last_exc = pe
            continue
        except Exception as e:
            print(f"Error writing to {path}: {e}")
            tried_paths.append((path, str(e)))
            last_exc = e
            continue

    if not saved:
        print("\n❌ Could not write CSV to any default location. Attempts:")
        for p, err in tried_paths:
            print(f" - {p} -> {err}")
        print("You can run the script with elevated permissions, close any program locking pubmed_papers.csv (e.g. Excel),")
        print("or modify the script to set a different output folder. Last error:")
        print(last_exc)

if __name__ == "__main__":
    main()