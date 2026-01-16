import os
import random
import string
import gzip
import time
import subprocess
import pandas as pd
import matplotlib.pyplot as plt
import shutil

# --- Configuration ---
NUM_FILES = 256
VOCAB_SIZE = 1000
WORDS_PER_FILE = 1_000_000
THREADS_TO_TEST = [1, 2, 4, 8, 16]
PROGRAM_NAME = "final.py" # The program to benchmark (e.g., app/final.py)
PYTHON_EXECUTABLE = "python3.13"
BENCHMARK_INPUT_DIR_NAME = "benchmark_inputs" # Temporary directory for generated input files
BENCHMARK_OUTPUT_DIR_NAME = "benchmark_temp_outputs" # Temporary outputs from final.py runs
FINAL_REPORT_OUTPUT_DIR_NAME = "outputs" # Final threads.svg and threads.csv location (project root/outputs)


# --- Paths ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__)) # This is 'app'
PROJECT_ROOT_DIR = os.path.dirname(BASE_DIR)

BENCHMARK_INPUT_DIR = os.path.join(BASE_DIR, BENCHMARK_INPUT_DIR_NAME) # e.g., app/benchmark_inputs
BENCHMARK_OUTPUT_DIR = os.path.join(BASE_DIR, BENCHMARK_OUTPUT_DIR_NAME) # e.g., app/benchmark_temp_outputs
FINAL_REPORT_OUTPUT_DIR = os.path.join(PROJECT_ROOT_DIR, FINAL_REPORT_OUTPUT_DIR_NAME) # e.g., project_root/outputs

# --- Helper Functions ---

def generate_random_words(count, min_len=5, max_len=10):
    """Generates a list of unique random words."""
    words = set()
    attempts = 0
    max_attempts_per_word = 1000 # Prevent infinite loop if vocab size is too large for min/max len
    
    print(f"Generating {count} unique random words...")
    while len(words) < count:
        length = random.randint(min_len, max_len)
        word = ''.join(random.choice(string.ascii_lowercase) for _ in range(length))
        if word not in words:
            words.add(word)
            attempts = 0 # Reset attempts for new word
        else:
            attempts += 1
            if attempts > max_attempts_per_word:
                print(f"Warning: Could not generate {count} unique words with given length constraints after many attempts. Generated {len(words)} unique words.")
                break # Break if struggling to find unique words
    print(f"Generated {len(words)} unique words.")
    return list(words)

def create_compressed_input_files(target_dir, vocab, num_files, words_per_file):
    """Creates N compressed input files, each with M random words from vocabulary."""
    print(f"Creating {num_files} input files in {target_dir}...")
    os.makedirs(target_dir, exist_ok=True)
    
    for i in range(num_files):
        filename = f"file_{i}.txt.gz"
        filepath = os.path.join(target_dir, filename)
        
        # Generate words for the current file
        file_words = [random.choice(vocab) for _ in range(words_per_file)]
        content = ' '.join(file_words).encode('utf-8')
        
        with gzip.open(filepath, 'wb') as f:
            f.write(content)
        
        if (i + 1) % (num_files // 10 if num_files >= 10 else 1) == 0:
            print(f"  {i+1}/{num_files} files created.")
    print("Input file generation complete.")


def run_word_count_program(program_name, input_dir, output_filepath, threads, use_nogil):
    """Runs the word count program (e.g., final.py) and measures execution time."""
    env = os.environ.copy()
    if use_nogil:
        env["PYTHONASYNCIOGIL"] = "0"
        gil_status = "without GIL"
    else:
        env.pop("PYTHONASYNCIOGIL", None) # Ensure GIL is enabled by removing the env var
        gil_status = "with GIL"

    print(f"Running '{program_name}' {gil_status} with {threads} threads. Input: {input_dir}, Output: {output_filepath}")

    # The command should assume program_name is executable from the `cwd=BASE_DIR` (app/ directory)
    command = [
        PYTHON_EXECUTABLE,
        program_name,
        "--input", os.path.relpath(input_dir, start=BASE_DIR), # Make paths relative to cwd for subprocess
        "--output", os.path.relpath(output_filepath, start=BASE_DIR), # Make paths relative to cwd for subprocess
        "--threads", str(threads)
    ]
    
    start_time = time.time()
    try:
        # Run from the 'app' directory, so `final.py` resolves to `app/final.py`
        # and input/output paths are relative to 'app'.
        subprocess.run(command, check=True, env=env, cwd=BASE_DIR, capture_output=True, text=True) 
    except subprocess.CalledProcessError as e:
        print(f"Error running program '{program_name}':")
        print(f"  Command: {' '.join(e.cmd)}")
        print(f"  Stderr: {e.stderr}")
        print(f"  Stdout: {e.stdout}")
        return None
    except FileNotFoundError:
        print(f"Error: Python executable '{PYTHON_EXECUTABLE}' or program '{program_name}' not found.")
        print("Please ensure 'python3.13' is in your PATH and 'final.py' exists in the 'app/' directory.")
        return None
    end_time = time.time()
    return end_time - start_time

def cleanup_dirs(dirs):
    """Removes specified directories."""
    for d in dirs:
        if os.path.exists(d):
            print(f"Cleaning up directory: {d}")
            shutil.rmtree(d)

def main():
    # --- Setup directories ---
    print("Setting up directories...")
    # Clean up temporary directories first
    cleanup_dirs([BENCHMARK_INPUT_DIR, BENCHMARK_OUTPUT_DIR])
    # Ensure final report output directory exists (don't clean it if it contains other user data)
    os.makedirs(BENCHMARK_INPUT_DIR, exist_ok=True)
    os.makedirs(BENCHMARK_OUTPUT_DIR, exist_ok=True)
    os.makedirs(FINAL_REPORT_OUTPUT_DIR, exist_ok=True)


    # --- Generate input files ---
    vocabulary = generate_random_words(VOCAB_SIZE)
    create_compressed_input_files(BENCHMARK_INPUT_DIR, vocabulary, NUM_FILES, WORDS_PER_FILE)

    # --- Run benchmarks ---
    gil_times = []
    nogil_times = []
    
    # PROGRAM_NAME will be 'final.py'. It's expected to be in BASE_DIR (app/).
    # The subprocess will be run with cwd=BASE_DIR.
    # Input and output paths will be made relative to BASE_DIR for the subprocess command.
    program_to_run = PROGRAM_NAME 

    for threads in THREADS_TO_TEST:
        # Run with GIL
        output_filepath_gil = os.path.join(BENCHMARK_OUTPUT_DIR, f"output_{threads}_gil.csv")
        time_gil = run_word_count_program(program_to_run, BENCHMARK_INPUT_DIR, output_filepath_gil, threads, False)
        gil_times.append(time_gil)
        
        # Run without GIL
        output_filepath_nogil = os.path.join(BENCHMARK_OUTPUT_DIR, f"output_{threads}_nogil.csv")
        time_nogil = run_word_count_program(program_to_run, BENCHMARK_INPUT_DIR, output_filepath_nogil, threads, True)
        nogil_times.append(time_nogil)
    
    print("\nBenchmark results:")
    for i, threads in enumerate(THREADS_TO_TEST):
        print(f"Threads: {threads}, GIL: {gil_times[i]:.2f}s, NoGIL: {nogil_times[i]:.2f}s")

    # --- Save performance data to CSV ---
    performance_df = pd.DataFrame({
        'threads': THREADS_TO_TEST,
        'gil_seconds': gil_times,
        'nogil_seconds': nogil_times
    })
    csv_output_path = os.path.join(FINAL_REPORT_OUTPUT_DIR, "threads.csv")
    performance_df.to_csv(csv_output_path, index=False)
    print(f"\nPerformance data saved to: {csv_output_path}")

    # --- Create Matplotlib graph ---
    plt.figure(figsize=(10, 6))
    plt.plot(THREADS_TO_TEST, gil_times, 'b.-', label='Python 3.13 (with GIL)', markersize=10)
    plt.plot(THREADS_TO_TEST, nogil_times, 'yx--', label='Python 3.13 (without GIL)', markersize=10)
    
    plt.xlabel("Number of Threads")
    plt.ylabel("Execution Time (seconds)")
    plt.title("Word Count Performance Benchmark (GIL vs No-GIL)")
    plt.xticks(THREADS_TO_TEST)
    plt.grid(True)
    plt.legend()
    
    svg_output_path = os.path.join(FINAL_REPORT_OUTPUT_DIR, "threads.svg")
    plt.savefig(svg_output_path)
    print(f"Performance graph saved to: {svg_output_path}")

    # --- Final Cleanup ---
    cleanup_dirs([BENCHMARK_INPUT_DIR, BENCHMARK_OUTPUT_DIR])

if __name__ == "__main__":
    main()

