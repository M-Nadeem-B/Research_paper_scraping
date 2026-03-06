import time
import pandas as pd
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
from urllib.parse import quote_plus

# --- Setup and Configuration ---

def initialize_driver(headless=False):
    """Initializes the Chrome WebDriver using webdriver_manager."""
    try:
        service = Service(ChromeDriverManager().install())
        options = webdriver.ChromeOptions()
        
        if headless:
            options.add_argument('--headless')
            options.add_argument('--no-sandbox')
            options.add_argument('--disable-dev-shm-usage')
        
        # Additional options to avoid detection
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        
        driver = webdriver.Chrome(service=service, options=options)
        return driver
    except Exception as e:
        print(f"Error initializing WebDriver: {e}")
        print("Please ensure Chrome is installed and updated.")
        return None

def scrape_google_scholar(driver, query, max_results=300):
    """
    Performs the search on Google Scholar and extracts paper details.
    """
    GOOGLE_SCHOLAR_URL = "https://scholar.google.com/scholar"
    encoded_query = quote_plus(query)
    search_url = f"{GOOGLE_SCHOLAR_URL}?q={encoded_query}"
    driver.get(search_url)

    print(f"\n--- Searching Google Scholar for: {query} ---")
    results_list = []

    try:
        # Wait until the search results container is present
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.ID, "gs_res_ccl_mid"))
        )

        # Find all individual paper containers
        paper_results = driver.find_elements(By.CLASS_NAME, "gs_r")[:max_results]

        if not paper_results:
            print("No papers found for this query.")
            return []

        for result in paper_results:
            # 1. Title
            try:
                title_element = result.find_element(By.TAG_NAME, "h3")
                title = title_element.text
            except:
                title = "N/A (Title not found)"

            # 2. Link/DOI
            try:
                link_element = result.find_element(By.CSS_SELECTOR, 'h3 a')
                link = link_element.get_attribute('href')
            except:
                link = "N/A (Link not found)"

            # 3. Authors and Source
            try:
                authors_source_element = result.find_element(By.CLASS_NAME, "gs_a")
                authors_source_text = authors_source_element.text
                parts = authors_source_text.split(' - ')

                authors = parts[0].strip() if len(parts) > 0 else "N/A"
                source = parts[1].strip() if len(parts) > 1 else "N/A"
                year = parts[2].strip() if len(parts) > 2 else "N/A"
            except:
                authors = "N/A (Authors not found)"
                source = "N/A (Source not found)"
                year = "N/A"

            # 4. Citations count
            try:
                cited_by = result.find_element(By.XPATH, ".//a[contains(text(), 'Cited by')]").text
                citations = cited_by.replace("Cited by ", "")
            except:
                citations = "0"

            # 5. Abstract/Snippet
            try:
                snippet = result.find_element(By.CLASS_NAME, "gs_rs").text
            except:
                snippet = "N/A"

            results_list.append({
                "query": query,
                "title": title,
                "authors": authors,
                "source": source,
                "year": year,
                "citations": citations,
                "snippet": snippet,
                "link": link,
                "database": "Google Scholar"
            })

    except Exception as e:
        print(f"An error occurred during scraping: {e}")

    time.sleep(2)  # Be polite to the server
    return results_list

def scrape_pubmed(driver, query, max_results=300):
    """
    Scrapes PubMed for research papers.
    """
    PUBMED_URL = "https://pubmed.ncbi.nlm.nih.gov"
    encoded_query = quote_plus(query)
    search_url = f"{PUBMED_URL}/?term={encoded_query}"
    driver.get(search_url)

    print(f"\n--- Searching PubMed for: {query} ---")
    results_list = []

    try:
        # Wait for results to load
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CLASS_NAME, "docsum-content"))
        )

        # Find all article containers
        articles = driver.find_elements(By.CLASS_NAME, "docsum-content")[:max_results]

        if not articles:
            print("No papers found for this query.")
            return []

        for article in articles:
            try:
                # Title
                title_element = article.find_element(By.CLASS_NAME, "docsum-title")
                title = title_element.text
                
                # Link
                link = title_element.get_attribute('href')
                
                # Authors
                try:
                    authors_element = article.find_element(By.CLASS_NAME, "docsum-authors")
                    authors = authors_element.text
                except:
                    authors = "N/A"
                
                # Journal and year
                try:
                    journal_element = article.find_element(By.CLASS_NAME, "docsum-journal-citation")
                    source_info = journal_element.text
                    # Try to extract year
                    parts = source_info.split('.')
                    year = parts[1].strip() if len(parts) > 1 else "N/A"
                    source = parts[0].strip() if len(parts) > 0 else source_info
                except:
                    source = "N/A"
                    year = "N/A"
                
                # Abstract snippet
                try:
                    snippet = article.find_element(By.CLASS_NAME, "docsum-snippet").text
                except:
                    snippet = "N/A"

                results_list.append({
                    "query": query,
                    "title": title,
                    "authors": authors,
                    "source": source,
                    "year": year,
                    "citations": "N/A",
                    "snippet": snippet,
                    "link": link,
                    "database": "PubMed"
                })

            except Exception as e:
                print(f"Error extracting article: {e}")
                continue

    except Exception as e:
        print(f"An error occurred during PubMed scraping: {e}")

    time.sleep(2)
    return results_list

def scrape_multiple_sources(driver, query, sources=['scholar'], max_results=300):
    """
    Scrapes multiple academic databases based on the sources list.
    
    Args:
        driver: Selenium WebDriver instance
        query: Search query string
        sources: List of sources to scrape ('scholar', 'pubmed')
        max_results: Maximum number of results per source
    """
    all_results = []
    
    for source in sources:
        if source.lower() == 'scholar':
            results = scrape_google_scholar(driver, query, max_results)
            all_results.extend(results)
        elif source.lower() == 'pubmed':
            results = scrape_pubmed(driver, query, max_results)
            all_results.extend(results)
        else:
            print(f"Unknown source: {source}")
    
    return all_results

def save_results(results, filename="research_papers__1.csv", deduplicate=True):
    """
    Saves results to a CSV file with optional deduplication.
    """
    if not results:
        print("No results to save.")
        return None
    
    df = pd.DataFrame(results)
    
    if deduplicate:
        initial_count = len(df)
        df.drop_duplicates(subset=['title', 'authors'], keep='first', inplace=True)
        final_count = len(df)
        print(f"\nDeduplication: {initial_count} -> {final_count} papers (removed {initial_count - final_count} duplicates)")
    
    df.to_csv(filename, index=False, encoding='utf-8')
    print(f"\nResults saved to: {filename}")
    return df

def main():
    """Main function to run the scraping process."""
    
    # Configuration
    HEADLESS = False  # Set to True to run without browser UI
    MAX_RESULTS_PER_QUERY = 300
    SOURCES = ['scholar']  # Options: 'scholar', 'pubmed'
    OUTPUT_FILE = "ai_pharmacy_papers.csv"
    
    # Search queries
    search_queries = [
        '("Artificial Intelligence" OR "Machine Learning") AND ("Clinical Pharmacy Practice" OR "Hospital Pharmacy") AND ("Patient Safety" OR "Medication Error Prevention")',
        '("Automation in Pharmacy" OR "Drug Utilisation Review") AND "Machine Learning" AND "Hospital"',
        '("Future of Clinical Pharmacy" OR "Evolving Pharmacist Role") AND ("AI Driven Healthcare" OR "Medication Therapy Management")'
    ]

    all_results = []
    driver = initialize_driver(headless=HEADLESS)

    if driver:
        try:
            for query in search_queries:
                results = scrape_multiple_sources(
                    driver, 
                    query, 
                    sources=SOURCES, 
                    max_results=MAX_RESULTS_PER_QUERY
                )
                all_results.extend(results)
                time.sleep(3)  # Delay between queries

            # Save results
            df = save_results(all_results, filename=OUTPUT_FILE, deduplicate=True)

            # Display summary
            print("\n" + "="*60)
            print("SCRAPING COMPLETED")
            print("="*60)
            
            if df is not None:
                print(f"\nTotal papers collected: {len(df)}")
                print(f"\nPapers by database:")
                print(df['database'].value_counts())
                print(f"\nPapers by year:")
                print(df['year'].value_counts().sort_index(ascending=False).head(10))
                
                # Print first few results
                print("\n" + "-"*60)
                print("SAMPLE RESULTS (First 3 papers):")
                print("-"*60)
                for i, row in df.head(3).iterrows():
                    print(f"\n[{i+1}] {row['title']}")
                    print(f"    Authors: {row['authors']}")
                    print(f"    Source: {row['source']}, {row['year']}")
                    print(f"    Citations: {row['citations']}")
                    print(f"    Link: {row['link']}")

        except KeyboardInterrupt:
            print("\n\nScraping interrupted by user.")
        except Exception as e:
            print(f"\nAn error occurred: {e}")
        finally:
            driver.quit()
            print("\nBrowser closed.")

if __name__ == "__main__":
    main()
