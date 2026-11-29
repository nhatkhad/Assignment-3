from flask import Flask, render_template, request
import time

from invertedIndex import ranked_search, load_seek_table, load_docMap

app = Flask(__name__)

# Load index information
seek_table = load_seek_table("index_of_index.json")
docMap = load_docMap()
N = len(docMap)


@app.route("/", methods=["GET", "POST"])
def home():

    results = []
    query = ""
    search_time = 0
    result_count = 0


    if request.method == "POST":

        query = request.form.get("query", "")

        start = time.perf_counter()

        ranked_results = ranked_search(
            query,
            seek_table,
            "inverted_index.txt",
            N
        )
        result_count = len(ranked_results)
        print("Result count:", result_count)
        end = time.perf_counter()

        search_time = (end - start) * 1000

        for docID, score in ranked_results[:10]:

            results.append({
                "url": docMap[str(docID)],
                "score": score
            })

    return render_template(
        "index.html",
        results=results,
        query=query,
        search_time=search_time,
        result_count=result_count
    )


if __name__ == "__main__":
    app.run(debug=True)