import sys
import os
import gzip
import threading
import queue
import pandas as pd
import pyarrow

# Shared data structures
work_queue = queue.Queue()
total_word_counts = {}
file_word_counts = {}
data_lock = threading.Lock()

def worker():
    """Worker thread function to process files from the queue."""
    while not work_queue.empty():
        try:
            filepath = work_queue.get_nowait()
        except queue.Empty:
            break

        filename = os.path.basename(filepath)
        print(f"start {filename}")

        local_word_counts = {}
        try:
            with gzip.open(filepath, 'rt', encoding='utf-8') as f:
                for line in f:
                    for word in line.split():
                        word = word.lower()
                        local_word_counts[word] = local_word_counts.get(word, 0) + 1
        except Exception as e:
            print(f"Error processing file {filename}: {e}", file=sys.stderr)
            continue

        with data_lock:
            file_word_counts[filename] = local_word_counts
            for word, count in local_word_counts.items():
                total_word_counts[word] = total_word_counts.get(word, 0) + count

        print(f"finish {filename}")


def main():
    """Main function to orchestrate the word counting process."""
    if len(sys.argv) != 4:
        print(f"Usage: python3 {sys.argv[0]} <input_directory> <output_file> <threads>", file=sys.stderr)
        sys.exit(1)

    input_dir = sys.argv[1]
    output_file = sys.argv[2]
    try:
        num_threads = int(sys.argv[3])
        if num_threads <= 0:
            raise ValueError
    except ValueError:
        print("Error: Number of threads must be a positive integer.", file=sys.stderr)
        sys.exit(1)

    # 1. Main thread checks the input directory for .txt.gz files
    if not os.path.isdir(input_dir):
        print(f"Error: Input directory not found: {input_dir}", file=sys.stderr)
        sys.exit(1)
        
    # 2. Main thread adds file paths for each .txt.gz file to the work queue
    filenames = [f for f in os.listdir(input_dir) if f.endswith('.txt.gz')]
    if not filenames:
        print(f"No .txt.gz files found in {input_dir}")
        sys.exit(0)
        
    for filename in filenames:
        work_queue.put(os.path.join(input_dir, filename))

    # 3. Main thread launches worker threads
    threads = []
    for _ in range(num_threads):
        thread = threading.Thread(target=worker)
        threads.append(thread)
        thread.start()

    # 5. Main thread waits for all worker threads to finish
    for thread in threads:
        thread.join()

    # 6. Main threads constructs output dataframe and writes output file
    all_words = sorted(total_word_counts.keys())
    file_columns = sorted(file_word_counts.keys())
    
    data = []
    for word in all_words:
        row = {'word': word, 'count': total_word_counts.get(word, 0)}
        for filename in file_columns:
            row[filename] = file_word_counts.get(filename, {}).get(word, 0)
        data.append(row)
            
    columns = ['word', 'count'] + file_columns
    df = pd.DataFrame(data, columns=columns)

    # Ensure output directory exists
    output_dir = os.path.dirname(output_file)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    # Write to file based on extension
    _, extension = os.path.splitext(output_file)
    
    try:
        if extension == '.csv':
            df.to_csv(output_file, index=False)
        elif extension == '.parquet':
            df.to_parquet(output_file, index=False)
        elif extension == '.arrow':
            df.to_feather(output_file)
        else:
            print(f"Error: Unsupported output format: {extension}", file=sys.stderr)
            sys.exit(1)
            
        print(f"Output written to {output_file}")
    except Exception as e:
        print(f"Error writing to output file {output_file}: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
