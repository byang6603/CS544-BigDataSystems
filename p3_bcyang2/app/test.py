import pytest
import subprocess
import os
import shutil
import gzip
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# --- Configuration ---
# PROGRAM_NAME will be set by the 'PROGRAM' environment variable
PROGRAM_NAME = os.environ.get("PROGRAM", "final.py")
PYTHON_EXECUTABLE = "python3.13"
BASE_DIR = os.path.dirname(os.path.abspath(__file__)) # This resolves to /app inside the docker container
TEST_TEMP_DIR = os.path.join(BASE_DIR, "test_temp")
INPUT_DIR = os.path.join(TEST_TEMP_DIR, "inputs")
OUTPUT_DIR = os.path.join(TEST_TEMP_DIR, "outputs")

# --- Helper Functions ---
def setup_test_environment():
    """Create necessary directories for testing."""
    shutil.rmtree(TEST_TEMP_DIR, ignore_errors=True)
    os.makedirs(INPUT_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

def teardown_test_environment():
    """Clean up test directories."""
    shutil.rmtree(TEST_TEMP_DIR, ignore_errors=True)

def create_compressed_input_file(filename, content):
    """Creates a gzipped text file in the input directory."""
    filepath = os.path.join(INPUT_DIR, filename)
    with gzip.open(filepath, 'wt', encoding='utf-8') as f:
        f.write(content)
    return filepath

def run_word_count_program(program_file, input_dir, output_file, threads):
    """Executes the word counting program."""
    program_path = os.path.join(BASE_DIR, program_file)
    command = [PYTHON_EXECUTABLE, program_path, input_dir, output_file, str(threads)]
    result = subprocess.run(command, capture_output=True, text=True)
    return result

def read_output_file(output_filepath):
    """Reads the output file into a pandas DataFrame based on its extension."""
    _, ext = os.path.splitext(output_filepath)
    ext = ext.lower()

    if ext == '.csv':
        return pd.read_csv(output_filepath)
    elif ext == '.parquet':
        return pd.read_parquet(output_filepath)
    elif ext == '.arrow':
        # Pandas' to_feather/read_feather is commonly used for .arrow files
        return pd.read_feather(output_filepath)
    else:
        raise ValueError(f"Unsupported output format for reading: {ext}")

def assert_dfs_equal(df_actual, df_expected, check_dtype=False):
    """Asserts two dataframes are equal, handling column order and data types."""
    # Ensure 'word' and 'count' columns are present and in the correct order
    expected_columns = ['word', 'count']

    # Get and sort file-specific columns for both actual and expected DataFrames
    actual_file_cols = sorted([col for col in df_actual.columns if col not in expected_columns])
    expected_file_cols = sorted([col for col in df_expected.columns if col not in expected_columns])

    # Construct the full expected column order
    full_expected_cols = expected_columns + expected_file_cols
    full_actual_cols = expected_columns + actual_file_cols

    # Check if column names are identical after sorting file columns
    pd.testing.assert_index_equal(pd.Index(full_actual_cols), pd.Index(full_expected_cols), check_order=True)

    # Reorder actual_df to match expected_df's column order
    df_actual = df_actual[full_expected_cols]
    df_expected = df_expected[full_expected_cols]

    # Sort by 'word' column for consistent row order
    df_actual = df_actual.sort_values(by='word').reset_index(drop=True)
    df_expected = df_expected.sort_values(by='word').reset_index(drop=True)

    pd.testing.assert_frame_equal(df_actual, df_expected, check_dtype=check_dtype)

# --- Fixtures ---
@pytest.fixture(scope="module", autouse=True)
def manage_test_environment_module_scope():
    """Setup and teardown the test environment once for all tests in the module."""
    setup_test_environment()
    yield
    teardown_test_environment()

@pytest.fixture(autouse=True)
def clear_dirs_for_each_test():
    """Clear input and output directories before each test to ensure isolation."""
    shutil.rmtree(INPUT_DIR, ignore_errors=True)
    shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
    os.makedirs(INPUT_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

# --- Test Data ---
# Reference expected output for simple case based on flash.py behavior
SIMPLE_INPUT_FILES = {
    "file1.txt.gz": "Hello world. Hello hello.\nAnother line.",
    "file2.txt.gz": "World world. Python is great.",
    "file3.txt.gz": "Test test. Hello.",
}

# The expected output DataFrame structure for the SIMPLE_INPUT_FILES,
# now treating words with trailing punctuation as distinct.
EXPECTED_DF_SIMPLE = pd.DataFrame({
    'word': ['another', 'great.', 'hello', 'hello.', 'is', 'line.', 'python', 'test', 'test.', 'world', 'world.'],
    'count': [1, 1, 2, 2, 1, 1, 1, 1, 1, 1, 2],
    'file1.txt.gz': [1, 0, 2, 1, 0, 1, 0, 0, 0, 0, 1],
    'file2.txt.gz': [0, 1, 0, 0, 1, 0, 1, 0, 0, 1, 1],
    'file3.txt.gz': [0, 0, 0, 1, 0, 0, 0, 1, 1, 0, 0],
})[['word', 'count', 'file1.txt.gz', 'file2.txt.gz', 'file3.txt.gz']] # Ensure column order


# Input files for case sensitivity and punctuation test
CASE_PUNCT_INPUT_FILES = {
    "case1.txt.gz": "WORD word Word. word! W.O.R.D. test",
    "case2.txt.gz": "another test WORD"
}

# Expected output for correct behavior regarding case/punctuation based on flash.py
EXPECTED_DF_CASE_PUNCT = pd.DataFrame({
    'word': ['another', 'test', 'w.o.r.d.', 'word', 'word!', 'word.'],
    'count': [1, 2, 1, 3, 1, 1],
    'case1.txt.gz': [0, 1, 1, 2, 1, 1],
    'case2.txt.gz': [1, 1, 0, 1, 0, 0],
})[['word', 'count', 'case1.txt.gz', 'case2.txt.gz']] # Ensure column order

# Test data for concurrency robustness test (many small files)
RACE_CONDITION_FILES = {f"file_{i}.txt.gz": f"word{i} count_{i}\nword{i}" for i in range(50)}


# --- Tests ---
@pytest.mark.parametrize("output_format", [".csv", ".parquet", ".arrow"])
def test_basic_word_count(output_format):
    """
    Tests basic word counting functionality with multiple files and different output formats.
    Covers 3 (formats) = 3 test runs.
    Flash.py is expected to pass all, others pass at least 1.
    """
    output_filepath = os.path.join(OUTPUT_DIR, f"output{output_format}")

    for filename, content in SIMPLE_INPUT_FILES.items():
        create_compressed_input_file(filename, content)

    result = run_word_count_program(PROGRAM_NAME, INPUT_DIR, output_filepath, 2) # Use 2 threads

    assert result.returncode == 0, \
        f"Program {PROGRAM_NAME} failed with error (exit code {result.returncode}):\n{result.stderr}\n{result.stdout}"
    assert os.path.exists(output_filepath), f"Output file {output_filepath} not created by {PROGRAM_NAME}"

    actual_df = read_output_file(output_filepath)
    assert_dfs_equal(actual_df, EXPECTED_DF_SIMPLE)


@pytest.mark.parametrize("output_format", [".csv", ".parquet", ".arrow"])
def test_case_punctuation_handling(output_format):
    """
    Tests how programs handle case sensitivity and punctuation.
    Covers 3 (formats) = 3 test runs.
    Designed to expose differences and potential failures.
    """
    output_filepath = os.path.join(OUTPUT_DIR, f"output_case_punct{output_format}")

    for filename, content in CASE_PUNCT_INPUT_FILES.items():
        create_compressed_input_file(filename, content)

    result = run_word_count_program(PROGRAM_NAME, INPUT_DIR, output_filepath, 2)

    assert result.returncode == 0, \
        f"Program {PROGRAM_NAME} failed with error (exit code {result.returncode}):\n{result.stderr}\n{result.stdout}"
    assert os.path.exists(output_filepath), f"Output file {output_filepath} not created by {PROGRAM_NAME}"

    actual_df = read_output_file(output_filepath)
    assert_dfs_equal(actual_df, EXPECTED_DF_CASE_PUNCT)


def test_no_input_files():
    """Tests program behavior when no .txt.gz files are found in the input directory."""
    output_filepath = os.path.join(OUTPUT_DIR, "empty_input_output.csv")

    # Input directory is created but left empty (no .txt.gz files)

    result = run_word_count_program(PROGRAM_NAME, INPUT_DIR, output_filepath, 1)

    # Programs should exit with 0 or 1, and no output file should be created.
    # flash.py and lite.py exit with 0, pro.py exits with 0.
    assert result.returncode == 0, \
        f"Program {PROGRAM_NAME} exited with error (exit code {result.returncode}):\n{result.stderr}\n{result.stdout}"
    assert not os.path.exists(output_filepath), f"Output file {output_filepath} was unexpectedly created by {PROGRAM_NAME}"
    assert "No .txt.gz files found" in result.stdout or "No .txt.gz files found" in result.stderr


@pytest.mark.parametrize("threads", [0, -1])
def test_invalid_threads_parameter(threads):
    """Tests program behavior with invalid number of threads (0 or negative)."""
    output_filepath = os.path.join(OUTPUT_DIR, f"invalid_threads_output_{threads}.csv")

    # Create one dummy file to ensure the program starts processing logic
    create_compressed_input_file("dummy.txt.gz", "hello")

    result = run_word_count_program(PROGRAM_NAME, INPUT_DIR, output_filepath, threads)

    # All programs should exit with an error for invalid thread count (returncode 1)
    assert result.returncode == 1, \
        f"Program {PROGRAM_NAME} unexpectedly succeeded with {threads} threads:\n{result.stderr}\n{result.stdout}"
    assert "Error: Number of threads must be a positive integer." in result.stderr or \
           "Usage: python3" in result.stderr or \
           "Error: Number of threads must be a positive integer." in result.stdout


def test_concurrency_robustness():
    """
    Tests for concurrency issues in programs (race conditions in queue handling).
    Expected to pass for flash.py, and likely fail for lite.py and pro.py due to their worker logic.
    """
    output_filepath = os.path.join(OUTPUT_DIR, f"concurrency_test_output.csv")

    # Create many input files
    for filename, content in RACE_CONDITION_FILES.items():
        create_compressed_input_file(filename, content)

    # Run the program with multiple threads (e.g., 4) to increase chances of race conditions
    result = run_word_count_program(PROGRAM_NAME, INPUT_DIR, output_filepath, 4)

    # Check if the program exited successfully, and output file was created
    assert result.returncode == 0, \
        f"Program {PROGRAM_NAME} failed with error (exit code {result.returncode}):\n{result.stderr}\n{result.stdout}"
    assert os.path.exists(output_filepath), f"Output file {output_filepath} not created by {PROGRAM_NAME}"

    # Calculate expected word counts based on RACE_CONDITION_FILES
    expected_total_counts = {}
    expected_file_counts = {f: {} for f in RACE_CONDITION_FILES.keys()}
    for filename, content in RACE_CONDITION_FILES.items():
        words = content.lower().split()
        for word in words:
            expected_total_counts[word] = expected_total_counts.get(word, 0) + 1
            expected_file_counts[filename][word] = expected_file_counts[filename].get(word, 0) + 1

    expected_data = []
    sorted_filenames = sorted(RACE_CONDITION_FILES.keys())
    for word in sorted(expected_total_counts.keys()):
        row = {'word': word, 'count': expected_total_counts[word]}
        for filename in sorted_filenames:
            row[filename] = expected_file_counts[filename].get(word, 0)
        expected_data.append(row)

    expected_df = pd.DataFrame(expected_data)
    expected_df = expected_df[['word', 'count'] + sorted_filenames]

    actual_df = read_output_file(output_filepath)

    # This assertion is expected to FAIL for lite.py and pro.py due to their concurrency bugs.
    # flash.py is expected to pass this.
    assert_dfs_equal(actual_df, expected_df)
