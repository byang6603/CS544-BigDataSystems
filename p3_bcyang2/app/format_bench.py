import os
import sys
import time
import subprocess
import pandas as pd
import matplotlib.pyplot as plt
import gzip
import random
import string
import shutil
import pyarrow as pa
import pyarrow.parquet as pq

# --- Configuration Constants ---
NUM_FILES = 256
VOCAB_SIZE = 1000
WORDS_PER_FILE = 1_000_000
PROGRAM_NAME = "final.py"
PYTHON_EXECUTABLE = "python3.13"
DEFAULT_THREADS_FOR_FINAL = 8 # threads for final.py itself

BENCHMARK_INPUT_DIR_NAME = "format_bench_inputs"
BENCHMARK_OUTPUT_DIR_NAME = "format_bench_temp_outputs"

BASE_DIR = os.path.dirname(os.path.abspath(__file__)) # This is 'app'

BENCHMARK_INPUT_DIR = os.path.join(BASE_DIR, BENCHMARK_INPUT_DIR_NAME)
BENCHMARK_OUTPUT_DIR = os.path.join(BASE_DIR, BENCHMARK_OUTPUT_DIR_NAME)

# --- Utility Functions ---

def generate_random_words(count, min_len=5, max_len=10):
    """Generates a list of random words."""
    words = []
    for _ in range(count):
        length = random.randint(min_len, max_len)
        word = ''.join(random.choice(string.ascii_lowercase) for _ in range(length))
        words.append(word)
    return words

def create_compressed_input_files(target_dir, vocab, num_files, words_per_file):
    """Creates gzipped text files with random words."""
    print(f"Generating {num_files} input files in {target_dir}...")
    os.makedirs(target_dir, exist_ok=True)
    for i in range(num_files):
        filename = os.path.join(target_dir, f"file_{i}.txt.gz")
        content = []
        for _ in range(words_per_file):
            content.append(random.choice(vocab))
        content_str = " ".join(content)
        with gzip.open(filename, 'wt', encoding='utf-8') as f:
            f.write(content_str)
    print("Input file generation complete.")

def run_word_count_program(program_name, input_dir, output_filepath, threads):
    """Runs the word count program (final.py) with specified parameters."""
    print(f"Running {program_name} to generate {os.path.basename(output_filepath)}...")
    program_path = os.path.join(BASE_DIR, program_name)
    command = [
        PYTHON_EXECUTABLE,
        program_path,
        input_dir,
        output_filepath,
        str(threads)
    ]

    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
        print(f"Successfully ran {program_name}. Output: {output_filepath}")
    except subprocess.CalledProcessError as e:
        print(f"Error running {program_name}:")
        print(f"  STDOUT: {e.stdout}")
        print(f"  STDERR: {e.stderr}")
        sys.exit(1)

def read_and_sum_count(filepath):
    """Reads the 'count' column from a file and computes its sum, timing the operation."""
    print(f"Reading and summing 'count' from {filepath}...")
    start_time = time.perf_counter()
    df = None
    if filepath.endswith(".csv"):
        df = pd.read_csv(filepath)
    elif filepath.endswith(".parquet"):
        parquet_file = pq.ParquetFile(filepath)
        table = parquet_file.read(columns=['count'])
        count_array = table['count']
        total_count_sum = pa.compute.sum(count_array).as_py()
    elif filepath.endswith(".arrow"):
        with pa.memory_map(filepath, 'r') as source:
            reader = pa.ipc.open_file(source)
            table = reader.read_all()
            df = table.to_pandas()
    else:
        raise ValueError(f"Unsupported file format for reading: {filepath}")

    # Ensure 'count' column exists before summing
    if 'count' not in df.columns:
        raise ValueError(f"Column 'count' not found in {filepath}")

    total_count_sum = df['count'].sum()
    end_time = time.perf_counter()
    read_seconds = end_time - start_time
    print(f"Sum of 'count' for {filepath}: {total_count_sum}, Time taken: {read_seconds:.4f} seconds")
    return read_seconds

def cleanup_dirs(dirs):
    """Removes specified directories."""
    for d in dirs:
        if os.path.exists(d):
            print(f"Cleaning up directory: {d}")
            shutil.rmtree(d)

def main():
    if len(sys.argv) != 2:
        print("Usage: python3.13 format_bench.py <output_directory>")
        sys.exit(1)

    output_directory = sys.argv[1]
    os.makedirs(output_directory, exist_ok=True)
    os.makedirs(BENCHMARK_OUTPUT_DIR, exist_ok=True) # Ensure temp output dir for final.py exists

    print(f"Starting format benchmark. Output will be saved to: {output_directory}")

    # Generate input files
    vocab = generate_random_words(VOCAB_SIZE)
    create_compressed_input_files(BENCHMARK_INPUT_DIR, vocab, NUM_FILES, WORDS_PER_FILE)

    results = []
    formats_to_test = ["csv", "parquet", "arrow"]

    for fmt in formats_to_test:
        output_filename = f"word_counts.{fmt}"
        program_output_filepath = os.path.join(BENCHMARK_OUTPUT_DIR, output_filename)

        # Run final.py to generate output in the current format
        run_word_count_program(
            PROGRAM_NAME,
            BENCHMARK_INPUT_DIR,
            program_output_filepath,
            DEFAULT_THREADS_FOR_FINAL
        )

        # Time reading and summing
        read_time = read_and_sum_count(program_output_filepath)
        results.append({'format': fmt, 'read_seconds': read_time})

    # Cleanup temporary directories
    cleanup_dirs([BENCHMARK_INPUT_DIR, BENCHMARK_OUTPUT_DIR])

    # Create DataFrame and save CSV
    formats_df = pd.DataFrame(results)
    formats_csv_path = os.path.join(output_directory, "formats.csv")
    formats_df.to_csv(formats_csv_path, index=False)
    print(f"\nBenchmark results saved to: {formats_csv_path}")
    print(formats_df)

    # Create and save plot
    plt.figure(figsize=(10, 6))
    plt.bar(formats_df['format'], formats_df['read_seconds'], color=['skyblue', 'lightcoral', 'lightgreen'])
    plt.xlabel('Output Format')
    plt.ylabel('Time to Read and Sum "count" Column (seconds)')
    plt.title('Time to Read and Sum "count" Column by Output Format')
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    formats_svg_path = os.path.join(output_directory, "formats.svg")
    plt.savefig(formats_svg_path)
    print(f"Benchmark plot saved to: {formats_svg_path}")

if __name__ == "__main__":
    main()
