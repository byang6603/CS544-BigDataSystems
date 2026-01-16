Please create a multi-threaded word counting program that processes compressed text files in a /inputs directory as .txt.gz files and outputs the result in the /outputs directory in the specified file name

The program should take these arguments:
    python3 <program_name> <input_directory> <output_file> <threads>

    <input_directory>: directory containing the .txt.gz compressed input files. Process all .txt.gz files found in the input directory. Files should contain plain text with words separated by whitespace.
    <output_file>: Path for the output file (extension speficied by inputL .csv .parquet or.arrow)
    <threads>: number of worker threads to use for processing

Word countain constraints:
    Case insensitive: Convert all words to lowercase before counting them
    Split on any whitespacce (space, tab, newline)
    Do not remove punctuation (treat "hello" and "hello." as unique words)
    Count occurences per file AND overall occurances throughout all files

Output format:
    Columns:
        'word': The word in lowercase
        'count': the Total occurence of the word across all input files
        One column per input file: Count of the word from that specific file. The column name should be the same as the input FILENAME

    For example if the input directory had the files: file1.txt.gz, file2.txt.gz, file3.txt.gz, then the output should contain the columns: word, count, file1.txt.gz, file2.txt.gz, file3.txt.gz
    An example of how the table should look is like this:

        word, count, file1.txt.gz, file2.txt.gz, file3.txt.gz
        hello, 7, 3, 2, 2
        world, 4, 2, 0, 2
    
    notice that the count column is the sum of all of the following columns.

    Make sure to support:
        .csv
        .parquet
        .arrow

Threading requirements:
    Make sure to launch exactly <threads> worker threads
    use python's threading module. Make use of Locks when appropriate (eg release lock I/O operations) to minimize the time a worker thread is not active
    Main thread must wait for all worker threads to finish processing before writing the output file
    use threading.Lock() for protecting and changing shared data structures, all changes to shared word counts hsould be protected by locks.

File processing requirements:
    Each file must be process by exactly ONE thread
    No file should be split across multiple threads
    Threads should pull files from a shared work queue
    When a thread starts processing a file print "start <filename>". Then when it finishes processing a file print "finish <filename>"
        eg:
            start file1.txt.gz
            start file2.txt.gz
            finish file1.txt.gz
            finish file2.txt.gz

Required Libraries:
    threading: for thread and lock creation for safe changes to shared data structures and variables
    gzip: for decompressing .txt.gz files
    os: for access to other directories
    queue.Queue: for worker queue
    pandas and pyarrow: for csv, parquet, and arrow format support


Data Structures:
    Lock for shared data: Only a single lock shold have access to shared data/dictionaries at a time
    Work queue: Thread-safe queue containing file paths to process
    Shared word count dictionary: Each key is a word and the total is the total number of times the word has appeared in all processed files: {word: total}
    File word count dictionary: One dictionary for each file where the key is the filename and the value is a dictionary with key word and value count: {filename: {word: count}}

From start to end the program should:
    1. Main thread checks the input directory for .txt.gz files
    2. Main thread adds file paths for each .txt.gz file to the work queue
    3. Main thread launches worker threads
    4. Worker threads pull a file from the work queue, print out 'start <filename> upon start, decompresses and reads the file, count the words (no need to hold lock since you are not updating shared data yet), acquire lock to update shared word count dictionary, release the lock, print 'finish <filename>', and then repeat until there are no more files to process
    5. Main thread waits for all worker threads to finish
    6. Main threads writes output dataframe and constructs output file with the appropriate format in the outputs directory
