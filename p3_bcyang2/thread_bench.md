Make a program called thread_bench.py in the app directory that does the following:

    generate exactly 256 txt.gz files
    use vocabulary from 1,000 randomly generated words
    each file should contain 1 million occurences of these words

    Then run final.py on these files 1, 2, 4, 8, and 16 threads, recording the time it takes (in seconds)for python3.13 (with GIL) and python3.13(without GIL) to process all of the generated files.

    When you have all of the data create a matplotlib graph where the X-axis represents the number of threads and the Y-axis has the execution time in seconds. Graph the python3.13 with GIL performance with a solid blue line with dots as the datapoints and the python3.13 without GIL as a dotted yellow line with x's as the datapoints. Finally save the image to a file called "threads.svg" and the performance in a file called "threads.csv" with columns like this: threads, gil_seconds, nogil_seconds. 

    Finally save the output files in the /outputs directory
