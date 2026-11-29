This project is split into 2 components. Build and Search. using the DEVELOPER.zip
In order to get this project going, you must build the inverted index first. This is done
by doing: 
python3.13 invertedIndex.py build
after typing that in the commandline in the same directory, the program should run and produce a index of the documents in the DEVELOPER.zip
Additionally, the build program will create the index partially. Meaning not all of the index will be on the memory and will be on the disk.
This takes about ~40 minutes to build

After the index is built, you can now run the search portion of the program.
The search program will begin once we run this is inputed:
python3.13 invertedIndex.py search
The search program will create an index of the inverted index making search not load the complete index onto memory
The program will proceed to ask you to type in a query, which it will then compare against the inverted index to find the top 5 most related websites to the query
the search will provide some logistic information after each search for data collections
to end the program, simply type "quit" and the program will end

In order to access the webGUI that we made, continue with building the index first. However after that is built, instead of doing python3.13 invertedIndex.py search
you will type in the commandline:
python3 app.py 
This will bring up a popup to access the web browser in which it will act the same as the search program but with a web gui instead of a command line prompt