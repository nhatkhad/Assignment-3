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
#global
ps = PorterStemmer()
#SCORING AND TEXT EXTRACTION
def idf(term, index, N):
    """
    this method helps the calculate the inverse document frequency. We chose this using base-10 log 
    """
    df = len(index[term])
    return math.log10(N / df)

def read(file):
    """
    reads the json file and extracts the HTML from the content field for purely clean text
    """
    try:
        with open(file, "r", encoding="utf-8") as f:
            data = json.load(f)

        soup = BeautifulSoup(
            data["content"],
            "html.parser"
        )

        return soup.get_text(" ")

    except Exception as e:
        print(f"Skipping problematic file: {file}")
        print(f"Error: {e}")
        return ""

#TOKENIZATION
def tokenize(text):
    """
    converts text to lower case and extracts alphanumberic ascii tokens in one pass
    """
    fileList = []
    delimiters = set("_- \t\n.,*!?;:()[]/{}\"'")

    start = None
    text = text.casefold()

    for i, ch in enumerate(text):
        if ch not in delimiters and ch.isalnum() and ch.isascii():
            if start is None:
                start = i
        else:
            if start is not None:
                fileList.append(text[start:i])
                start = None

    if start is not None:
        fileList.append(text[start:])

    return fileList

def stem_tokens(tokens):
    """
    stems all tokens using Porter stemming
    """
    return [ps.stem(token) for token in tokens]

#INDEX CONSTRUCTION
    
def updateIndex(index, freq, fId):
    """
    appends the document id and the term frequencies into the inverted index
    """
    for token, tf in freq.items():

        if token not in index:
            index[token] = []

        index[token].append((fId, tf))
    return

def load_seek_table(seek_file):
    with open(seek_file, "r", encoding="utf-8") as f:
        return json.load(f)

def get_postings(term, index_file, seek_table):

    if term not in seek_table:
        return None
    #proof that we are reading the files from the disk and not loaded from the main memory

    #print(f"Seeking to byte {seek_table[term]} for '{term}'")
    
    with open(index_file, "r", encoding="utf-8") as f:

        f.seek(seek_table[term])

        return f.readline().strip()

def parse_posting(line):

    postings = []

    if ":" not in line:
        return postings

    _, posting_data = line.split(":", 1)

    matches = re.findall(
        r"\(dID(\d+),tf([0-9.]+)\)",
        posting_data
    )

    for docID, tf in matches:
        postings.append(
            (int(docID), float(tf))
        )

    return postings

def inverseIndex(folder):
    """
    goes through all the extracted files and builds the invrted index and URL lookup
    """
    index = {}
    docMap = {}
    fId = 0

    for files in folder:
        
        text = read(files)
        if not text:
            continue
        fId += 1
        with open(files, "r", encoding="utf-8") as f:
            data = json.load(f)
        docMap[fId] = data["url"]
        tokens = tokenize(text)
        tokens = stem_tokens(tokens)
        freq = Counter(tokens)
        updateIndex(index, freq, fId)
    return index, docMap

def create_index_file(index, index_file, seek_file):
    """
    makes a human readable file for the inverted text where it is sorted alphabetically by term
    """
    seek_table = {}
    with open(index_file, "w", encoding="utf-8") as f:
        for word in sorted(index.keys()):

            # Save the byte position
            seek_table[word] = f.tell()

            postings = []

            for doc_id, frequency in index[word]:
                postings.append(f"(dID{doc_id},tf{frequency})")

            f.write(f"{word}:"+ ",".join(postings)+ "\n")

    # Save the index-of-index
    with open(seek_file, "w", encoding="utf-8") as f:
        json.dump(seek_table, f)


#RANKED QUERY RETRIEVAL



def ranked_search(query, seek_table, index_file, N):
    """
    Executes AND boolean ranked search using postings
    retrieved from disk through the seek table.
    """

    terms = tokenize(query)
    terms = stem_tokens(terms)

    scores = {}
    doc_sets = []

    for term in terms:

        if term not in seek_table:
            return []

        line = get_postings(term, index_file, seek_table)
        
        postings = parse_posting(line)

        if not postings:
            return []

        docs = set()

        df = len(postings)

        term_idf = math.log10(N / df)

        for docID, tf in postings:

            docs.add(docID)

            scores[docID] = (scores.get(docID, 0)+ (tf * term_idf))

        doc_sets.append(docs)

    valid_docs = set.intersection(*doc_sets)

    results = []

    for docID in valid_docs:
        results.append((docID, scores[docID]))

    return sorted(results, key=lambda x: x[1], reverse=True)

def load_docMap():

    with open("docMap.json","r",encoding="utf-8") as f:

        return json.load(f)
# index and search
# PIPELINE ORCHESTRATION AND CLI LOOP
def build_index():

    zip_path = "developer.zip"

    index_file = "inverted_index.txt"
    seek_file = "index_of_index.json"

    with tempfile.TemporaryDirectory() as temp_dir:

        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            zip_ref.extractall(temp_dir)

        json_files = sorted(
            Path(temp_dir).rglob("*.json")
        )

        print(f"Found {len(json_files)} JSON files.")

        index, docMap = inverseIndex(json_files)
        print("Documents:", len(docMap))
        print("Terms:", len(index))

        create_index_file(index, index_file, seek_file)

        with open( "docMap.json","w", encoding="utf-8") as f:
            json.dump(docMap, f)

        print("Index build complete.")

def search():

    print("Loading seek table...")

    seek_table = load_seek_table("index_of_index.json")

    docMap = load_docMap()

    N = len(docMap)

    print("Search ready.")

    while True:

        query = input("\nSearch: ")

        if query.lower() == "quit":
            break

        results = ranked_search(query, seek_table, "inverted_index.txt", N)

        print("\nTop Results:")

        for rank, (docID, score) in enumerate(results[:5],start=1):

            print(f"{rank}. "f"{docMap[str(docID)]}")




if __name__ == "__main__":

    if len(sys.argv) < 2:

        print(
            "Possible Usage:\n"
            "python3 invertedIndex.py build\n"
            "python3 invertedIndex.py search"
        )

        sys.exit(1)

    if sys.argv[1] == "build":

        build_index()

    elif sys.argv[1] == "search":

        search()

    else:

        print("Invalid command")