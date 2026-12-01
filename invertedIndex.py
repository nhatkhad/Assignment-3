import sys
import zipfile
import tempfile
from bs4 import BeautifulSoup
from pathlib import Path
from collections import Counter
from nltk.stem import PorterStemmer
import json
import math
import re
import time
import heapq
#global
ps = PorterStemmer()
#SCORING AND TEXT EXTRACTION
# Calculates how strongly a term distinguishes documents, using base-10 logarithms.
def idf(df, N):
    """
    this method helps the calculate the inverse document frequency. We chose this using base-10 log 
    """
    return math.log10(N / df)

# Extracts visible page text and counts terms, giving extra weight to prominent HTML tags.
def read(file):
    """
    reads the json file, extracts text, and applies weighting for important HTML tags
    """
    # Load the document JSON and parse its HTML content for text extraction.
    try:
        with open(file, "r", encoding="utf-8") as f:
            data = json.load(f)

        soup = BeautifulSoup(data["content"],"html.parser")

        # Accumulate weighted term counts in one counter for this document.
        freq = Counter()

#below here is the weighted frequency counter basically body gets 1 point, title gets 3, header gets 2, bold gets 1
        # Count all visible text first so ordinary body content provides the baseline score.
        body_text = soup.get_text(" ")

        for token in stem_tokens(tokenize(body_text)):
            freq[token] += 1
        #for token in tokenize(body_text):
            #freq[token] += 1

        # Add title weight because page titles are especially descriptive.
        for tag in soup.find_all("title"):
            for token in stem_tokens(tokenize(tag.get_text(" "))):
                freq[token] += 3

        # Add heading weight to emphasize prominent section names.
        for tag in soup.find_all(["h1", "h2", "h3"]):
            for token in stem_tokens(tokenize(tag.get_text(" "))):
                freq[token] += 2

        # Add a smaller emphasis weight to bold text.
        for tag in soup.find_all(["b", "strong"]):
            for token in stem_tokens(tokenize(tag.get_text(" "))):
                freq[token] += 1

        return freq

    # Skip malformed or unreadable documents so one bad file does not stop indexing.
    except Exception as e:
        print(f"Skipping problematic file: {file}")
        print(f"Error: {e}")
        return None

#TOKENIZATION
# Normalizes text and scans it once to produce ASCII alphanumeric tokens.
def tokenize(text):
    """
    converts text to lower case and extracts alphanumberic ascii tokens in one pass
    """
    # Store tokens in order as each token boundary is found.
    fileList = []
    delimiters = set("_- \t\n.,*!?;:()[]/{}\"'")

    # Track the start of the current token while scanning characters.
    start = None
    text = text.casefold()

    # Open a token on valid characters and close it at each delimiter or unsupported character.
    for i, ch in enumerate(text):
        if ch not in delimiters and ch.isalnum() and ch.isascii():
            if start is None:
                start = i
        else:
            # Include a final token when the text ends without a delimiter.
            if start is not None:
                fileList.append(text[start:i])
                # Track the start of the current token while scanning characters.
                start = None

    # Include a final token when the text ends without a delimiter.
    if start is not None:
        fileList.append(text[start:])

    return fileList

# Reduces tokens to their Porter stem so related word forms share one index entry.
def stem_tokens(tokens):
    """
    stems all tokens using Porter stemming
    """
    return [ps.stem(token) for token in tokens]

#INDEX CONSTRUCTION

# Writes one in-memory index batch to disk so large collections can be processed in chunks.
def write_partial_index(index, filename):
    # Serialize each sorted term and its postings as one line for later merging.
    with open(filename, "w", encoding="utf-8") as f:

        for word in sorted(index.keys()):

            postings = []

            for doc_id, frequency in index[word]:
                postings.append(
                    f"(dID{doc_id},tf{frequency})"
                )

            f.write(
                f"{word}:{','.join(postings)}\n"
            )

def parse_index_line(line):
    line = line.strip()

    if ":" not in line:
        return None, None

    term, postings = line.split(":", 1)

    return term, postings
# Adds a document's term frequencies to the inverted index under its document ID.
def updateIndex(index, freq, fId):
    """
    appends the document id and the term frequencies into the inverted index
    """
    # Append this document once for each term it contains.
    for token, tf in freq.items():

        if token not in index:
            index[token] = []

        index[token].append((fId, tf))
    return

# Loads the term-to-byte-offset map used to locate postings in the index file.
def load_seek_table(seek_file):
    with open(seek_file, "r", encoding="utf-8") as f:
        return json.load(f)

# Reads one term's postings directly from disk using its stored byte offset.
def get_postings(term, index_file, seek_table):

    # Return early when the term has no recorded location in the index.
    if term not in seek_table:
        return None
    #proof that we are reading the files from the disk and not loaded from the main memory

    #print(f"Seeking to byte {seek_table[term]} for '{term}'")
    
    with open(index_file, "r", encoding="utf-8") as f:

        f.seek(seek_table[term])

        return f.readline().strip()

# Converts a serialized postings line into document-ID and term-frequency pairs.
def parse_posting(line):

    postings = []

    # Ignore malformed lines that do not follow the term:postings format.
    if ":" not in line:
        return postings

    _, posting_data = line.split(":", 1)

    # Extract each document ID and its term frequency from the serialized postings.
    matches = re.findall(
        r"\(dID(\d+),tf([0-9.]+)\)",
        posting_data
    )

    for docID, tf in matches:
        postings.append(
            (int(docID), float(tf))
        )

    return postings

# Processes source documents, records their URLs, and periodically writes index batches to disk.
def inverseIndex(folder):
    """
    goes through all the extracted files and builds the invrted index and URL lookup
    """
    index = {}
    docMap = {}
    fId = 0
    partial_num = 0
    FLUSH_SIZE = 2000
    partial_files = []

    # Read each document, assign a compact ID, and add its terms to the current batch.
    for files in folder:
        
        freq = read(files)
        if not freq:
            continue
       
        fId += 1
        
        with open(files, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        docMap[fId] = data["url"]
        updateIndex(index, freq, fId)
        
        # Flush at the configured batch size to cap the amount of index data held in memory.
        if fId % FLUSH_SIZE == 0:

            partial_name = f"partial_{partial_num}.txt"

            print(f"Writing {partial_name}")

            write_partial_index(index, partial_name)

            partial_files.append(partial_name)

            partial_num += 1

            index.clear()
   
    # Write any remaining documents that did not fill a complete batch.
    if index:
        partial_name = f"partial_{partial_num}.txt"

        write_partial_index(index, partial_name)

        partial_files.append(partial_name)

    return partial_files, docMap

# Writes the final sorted index and a companion map for fast term lookup.
def create_index_file(index, index_file, seek_file):
    """
    makes a human readable file for the inverted text where it is sorted alphabetically by term
    """
    # Record each term line offset so searches can seek straight to its postings.
    seek_table = {}
    with open(index_file, "w", encoding="utf-8") as f:
        for word in sorted(index.keys()):

            # Save the byte position
            seek_table[word] = f.tell()

            postings = []

            for doc_id, frequency in index[word]:
                postings.append(f"(dID{doc_id},tf{frequency})")

            f.write(f"{word}:"+ ",".join(postings)+ "\n")

    # Persist the lookup offsets separately for fast startup and direct access.
    with open(seek_file, "w", encoding="utf-8") as f:
        json.dump(seek_table, f)

# Combines the postings from all batch files into one term-keyed index.

def merge_partial_indexes(partial_files,
                          output_index,
                          seek_file):
    #stores smallest term from each partial index
    heap = []
    #keep file handles open to read each partial index
    files = []

    seek_table = {}

    # Open all partial indexes
    for file_num, filename in enumerate(partial_files):

        f = open(filename, "r", encoding="utf-8")
        files.append(f)

        line = f.readline()

        if line:
            term, postings = parse_index_line(line)

            heapq.heappush(
                heap,
                (term, postings, file_num)
            )
    #write merged postings directly to the final index file
    with open(output_index, "w",
              encoding="utf-8") as out:
        term_count = 0
        #continue until every term from partial index has been processed
        while heap:

            smallest_term = heap[0][0]

            postings_for_term = []

            #
            # Collect every occurrence of that term
            #
            while heap and heap[0][0] == smallest_term:

                term, postings, file_num = heapq.heappop(heap)

                postings_for_term.append(postings)

                next_line = files[file_num].readline()

                if next_line:

                    next_term, next_postings = (
                        parse_index_line(next_line)
                    )
                    #insert next term from that file into the heap
                    heapq.heappush(
                        heap,
                        (
                            next_term,
                            next_postings,
                            file_num
                        )
                    )
            #count unique term in the final vocabulary
            term_count += 1
            seek_table[smallest_term] = out.tell()

            out.write(
                smallest_term
                + ":"
                + ",".join(postings_for_term)
                + "\n"
            )

    for f in files:
        f.close()

    with open(seek_file, "w",
              encoding="utf-8") as f:

        json.dump(seek_table, f)
    return term_count
#RANKED QUERY RETRIEVAL



# Finds documents containing every query term and ranks them by summed TF-IDF score.
def ranked_search(query, seek_table, index_file, N):
    """
    Executes AND boolean ranked search using postings
    retrieved from disk through the seek table.
    """

    # Apply the same tokenization and stemming used during indexing.
    terms = tokenize(query)
    terms = stem_tokens(terms)

    scores = {}
    doc_sets = []

    # Retrieve each query term and accumulate its contribution to candidate scores.
    for term in terms:

        # Return early when the term has no recorded location in the index.
        if term not in seek_table:
                return []

        line = get_postings(term, index_file, seek_table)
            
        postings = parse_posting(line)

        if not postings:
            return []

        docs = set()

        df = len(postings)

        term_idf = idf(df, N)

        for docID, tf in postings:

            docs.add(docID)

            scores[docID] = (scores.get(docID, 0)+ (tf * term_idf))

        doc_sets.append(docs)

    # AND semantics require a document to appear in every query term posting set.
    valid_docs = set.intersection(*doc_sets)

    # Keep scores only for documents satisfying all query terms.
    results = []

    for docID in valid_docs:
        results.append((docID, scores[docID]))

    return sorted(results, key=lambda x: x[1], reverse=True)

# Loads the document-ID-to-URL map used to display search results.
def load_docMap():

    with open("docMap.json","r",encoding="utf-8") as f:

        return json.load(f)
# index and search
# PIPELINE ORCHESTRATION AND CLI LOOP
# Runs the full indexing workflow from archive extraction through writing index files.
def build_index():

    # Define the input archive and output files produced by the build.
    zip_path = "developer.zip"

    index_file = "inverted_index.txt"
    seek_file = "index_of_index.json"

    # Use a temporary extraction directory so the archive contents are cleaned up afterward.
    with tempfile.TemporaryDirectory() as temp_dir:

        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            zip_ref.extractall(temp_dir)

        # Sort discovered files to make document ID assignment repeatable across builds.
        json_files = sorted(
            Path(temp_dir).rglob("*.json")
        )

        print(f"Found {len(json_files)} JSON files.")

        # Build batches, merge them, then report the collection size before saving outputs.
        partial_files, docMap = inverseIndex(json_files)

        term_count = merge_partial_indexes(
            partial_files,
            index_file,
            seek_file
        )
        print("Documents:", len(docMap))
        print("Terms:", term_count)

        with open( "docMap.json","w", encoding="utf-8") as f:
            json.dump(docMap, f)

        print("Index build complete.")

# Loads the saved lookup data and handles interactive ranked queries until the user quits.
def search():

    print("Loading seek table...")

    # Load the term offsets and URL lookup once before accepting queries.
    seek_table = load_seek_table("index_of_index.json")

    docMap = load_docMap()

    N = len(docMap)

    print("Search ready.")

    # Keep serving searches until the user enters the quit command.
    while True:

        query = input("\nType: quit to end.\nSearch:  ")

        if query.lower() == "quit":
            break
        # Measure only query execution so the displayed time reflects retrieval work.
        start = time.perf_counter()
        results = ranked_search(query, seek_table, "inverted_index.txt", N)
        end = time.perf_counter()

        elapsed_ms = (end - start) * 1000

        print(f"\nQuery time: {elapsed_ms:.2f} ms")
        print("Result-set count:", len(results))
        print("\nTop Results:")

        # Display at most the five highest-ranked document URLs.
        for rank, (docID, score) in enumerate(results[:5],start=1):

            print(f"{rank}. "f"{docMap[str(docID)]}")




# Run the selected build or search command only when this file is executed directly.
if __name__ == "__main__":

    # Require a command argument and show the supported commands when it is missing.
    if len(sys.argv) < 2:

        print(
            "Possible Usage:\n"
            "python3 invertedIndex.py build\n"
            "python3 invertedIndex.py search"
        )

        sys.exit(1)

    # Dispatch to the requested workflow, and report unsupported command names.
    if sys.argv[1] == "build":

        build_index()

    elif sys.argv[1] == "search":

        search()

    else:

        print("Invalid command")
