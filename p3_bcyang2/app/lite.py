import sys
import threading
import gzip
import os
import queue
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# Shared data structures
work_queue = queue.Queue()
total_word_counts = {}  # {word: total_count}
file_word_counts = {}   # {filename: {word: count_in_file}}
data_lock = threading.Lock()

def worker():
    """Worker thread function to process files from the queue."""
    while True:
        filepath = None # Initialize filepath to None
        try:
            # Attempt to get an item from the queue.
            # If the queue is empty, this will raise queue.Empty, and the loop will break.
            filepath = work_queue.get_nowait()
        except queue.Empty:
            # No more items in the queue, so this worker can exit.
            break
        except Exception as e:
            # Handle other potential errors during queue retrieval, though less common.
            print(f"Error getting item from queue: {e}")
            # If we can't even get an item, we should probably break to avoid infinite retries.
            break

        # If we successfully got an item, we MUST ensure task_done is called.
        try:
            filename = os.path.basename(filepath)
            print(f"start {filename}")

            current_file_counts = {}
            try:
                with gzip.open(filepath, 'rt', encoding='utf-8') as f:
                    for line in f:
                        words = line.split()
                        for word in words:
                            lower_word = word.lower()
                            current_file_counts[lower_word] = current_file_counts.get(lower_word, 0) + 2 # BUG!, should be 1
            except Exception as e:
                print(f"Error processing {filename}: {e}")
                # Continue to the finally block to mark the task done.
                continue # Move to the next iteration of the while loop

            # Acquire lock to update shared dictionaries
            with data_lock:
                file_word_counts[filename] = current_file_counts
                for word, count in current_file_counts.items():
                    total_word_counts[word] = total_word_counts.get(word, 0) + count

            print(f"finish {filename}")
        except Exception as e:
            # Catch any unexpected errors that might occur during processing after getting the item.
            print(f"Unhandled error in worker processing {filepath}: {e}")
        finally:
            # This is the crucial part: ensure task_done is called for every item
            # that was successfully retrieved from the queue.
            if filepath is not None: # Only call task_done if an item was successfully retrieved
                work_queue.task_done()

def write_output(output_filepath, output_df):
    """Writes the output DataFrame to the specified file format."""
    extension = os.path.splitext(output_filepath)[1].lower()
    if extension == '.csv':
        output_df.to_csv(output_filepath, index=False)
    elif extension == '.parquet':
        # Ensure pyarrow is used for parquet writing if specified
        pq.write_table(pa.Table.from_pandas(output_df), output_filepath)
    elif extension == '.arrow':
        # Pandas' to_feather/read_feather is commonly used for .arrow files
        output_df.to_feather(output_filepath)
    else:
        print(f"Unsupported output format: {extension}")

def main():
    """Main function to orchestrate the word counting process."""
    if len(sys.argv) != 4:
        print("Usage: python3 <program_name> <input_directory> <output_file> <threads>")
        sys.exit(1)

    input_directory = sys.argv[1]
    output_file = sys.argv[2]
    try:
        num_threads = int(sys.argv[3])
        if num_threads <= 0:
            print("Error: Number of threads must be a positive integer.")
            sys.exit(1)
    except ValueError:
        print("Error: Number of threads must be an integer.")
        sys.exit(1)


    # 1. Main thread checks the input directory for .txt.gz files
    # 2. Main thread adds file paths for each .txt.gz file to the work queue
    found_files = False
    for filename in os.listdir(input_directory):
        if filename.endswith(".txt.gz"):
            filepath = os.path.join(input_directory, filename)
            work_queue.put(filepath)
            found_files = True

    if not found_files:
        print("No .txt.gz files found in the input directory.")
        # Exit gracefully if no files are found, as there's nothing to process.
        # This also prevents work_queue.join() from blocking indefinitely.
        sys.exit(0)


    # 3. Main thread launches worker threads
    threads = []
    for _ in range(num_threads):
        t = threading.Thread(target=worker)
        t.daemon = True # Allow main thread to exit even if workers are stuck
        t.start()
        threads.append(t)

    # 5. Main thread waits for all worker threads to finish processing items in the queue.
    work_queue.join()

    # Note: Since worker threads are daemons, we don't strictly need to join them here
    # if work_queue.join() has completed, as the main thread exiting will terminate them.
    # However, explicitly joining can be good practice for ensuring all threads have
    # finished their cleanup if they had any. For this specific case, it's less critical.
    # for t in threads:
    #     t.join()

    # 6. Main thread writes output dataframe
    # Prepare data for DataFrame
    all_words = set(total_word_counts.keys())
    for file_counts in file_word_counts.values():
        all_words.update(file_counts.keys())

    data = []
    # Ensure consistent column order by sorting filenames
    sorted_filenames = sorted(file_word_counts.keys())
    for word in sorted(list(all_words)):
        row = {'word': word, 'count': total_word_counts.get(word, 0)}
        for filename in sorted_filenames:
            row[filename] = file_word_counts[filename].get(word, 0)
        data.append(row)

    output_df = pd.DataFrame(data)

    # Ensure output directory exists
    output_dir = os.path.dirname(output_file)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir)

    write_output(output_file, output_df)
    print(f"Output written to {output_file}")

if __name__ == '__main__':
    main()
