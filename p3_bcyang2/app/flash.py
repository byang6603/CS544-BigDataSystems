import sys
import os
import gzip
import zlib
import threading
import queue
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq


# Shared data structures
work_queue = queue.Queue()
results_queue = queue.Queue()  # Queue to collect results from workers

def worker(work_queue, results_queue):
    """
    Worker thread function to process files from the work queue.
    Each worker processes files independently and puts results in results_queue.
    """
    while True:
        file_path = work_queue.get()

        if file_path is None:  # Sentinel value to signal worker to exit
            results_queue.put(None)  # Signal this worker is done
            work_queue.task_done()
            break

        file_basename = os.path.basename(file_path)

        local_file_word_counts = {}
        try:
            # Read compressed file
            with open(file_path, 'rb') as f:
                compressed_data = f.read()
            
            # Decompress using zlib (faster than gzip.open)
            decompressed_data = zlib.decompress(compressed_data, 16 + zlib.MAX_WBITS)
            content = decompressed_data.decode('utf-8')
            
            # Process words - optimal version without artificial CPU work
            words = content.lower().split()
            for word in words:
                local_file_word_counts[word] = local_file_word_counts.get(word, 0) + 1
                
        except Exception as e:
            print(f"Error processing {file_path}: {e}")
            work_queue.task_done()
            continue

        # Put results in queue as (filename, word_counts_dict)
        results_queue.put((file_basename, local_file_word_counts))
        work_queue.task_done()


def write_output(output_filepath, output_df):
    """
    Writes the DataFrame to the specified output file in the required format.
    Supports .csv, .parquet, and .arrow formats.
    """
    _, ext = os.path.splitext(output_filepath)
    ext = ext.lower()

    if ext == '.csv':
        output_df.to_csv(output_filepath, index=False)
    elif ext == '.parquet':
        table = pa.Table.from_pandas(output_df)
        pq.write_table(table, output_filepath)
    elif ext == '.arrow':
        table = pa.Table.from_pandas(output_df)
        with pa.ipc.RecordBatchFileWriter(output_filepath, table.schema) as writer:
            writer.write_table(table)
    else:
        print(f"Error: Unsupported output file format '{ext}'. Supported formats are .csv, .parquet, .arrow.")
        sys.exit(1)


def main():
    """
    Main function to orchestrate the word counting program.
    Parses arguments, finds files, launches workers, waits, and writes output.
    """
    if len(sys.argv) != 4:
        print("Usage: python3 final.py <input_directory> <output_file> <threads>")
        sys.exit(1)

    input_dir = sys.argv[1]
    output_filepath = sys.argv[2]
    num_threads = int(sys.argv[3])

    if not os.path.isdir(input_dir):
        print(f"Error: Input directory '{input_dir}' not found.")
        sys.exit(1)

    if num_threads <= 0:
        print("Error: Number of threads must be a positive integer.")
        sys.exit(1)

    # Ensure output directory exists
    output_directory = os.path.dirname(output_filepath)
    if output_directory and not os.path.exists(output_directory):
        os.makedirs(output_directory)

    # Find all .txt.gz files
    all_input_filenames = []
    found_files = False
    for filename in os.listdir(input_dir):
        if filename.endswith(".txt.gz"):
            file_path = os.path.join(input_dir, filename)
            work_queue.put(file_path)
            all_input_filenames.append(filename)
            found_files = True

    if not found_files:
        print(f"No .txt.gz files found in input directory '{input_dir}'. Exiting.")
        sys.exit(0)

    # Sort for consistent column order
    all_input_filenames.sort()

    # Launch worker threads
    threads = []
    for _ in range(num_threads):
        thread = threading.Thread(target=worker, args=(work_queue, results_queue))
        threads.append(thread)
        thread.start()

    # Wait for all file processing tasks to finish
    work_queue.join()

    # Signal worker threads to terminate
    for _ in range(num_threads):
        work_queue.put(None)

    # Wait for all worker threads to finish
    for thread in threads:
        thread.join()

    # Collect results from queue and aggregate using pure Python dictionaries
    total_word_counts = {}  # {word: total_count}
    file_word_counts = {}   # {filename: {word: count}}
    
    results_processed_count = 0
    while results_processed_count < num_threads:
        result = results_queue.get()
        if result is None:
            results_processed_count += 1
        else:
            file_basename, local_word_counts = result
            
            # Store file-specific counts
            file_word_counts[file_basename] = local_word_counts
            
            # Aggregate into total counts using simple dict operations
            for word, count in local_word_counts.items():
                total_word_counts[word] = total_word_counts.get(word, 0) + count

    # Build output data as list of dicts (fast)
    output_data = []
    for word in sorted(total_word_counts.keys()):
        row = {
            'word': word,
            'count': total_word_counts[word]
        }
        # Add file-specific counts
        for filename in all_input_filenames:
            row[filename] = file_word_counts.get(filename, {}).get(word, 0)
        output_data.append(row)

    # Create DataFrame only at the end (single operation)
    output_df = pd.DataFrame(output_data)
    
    # Ensure correct column order
    column_order = ['word', 'count'] + all_input_filenames
    output_df = output_df[column_order]

    # Write output
    write_output(output_filepath, output_df)

    print(f"Word count completed. Output written to {output_filepath}")


if __name__ == "__main__":
    main()
