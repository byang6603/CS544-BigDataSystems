import os
import gzip

def create_compressed_test_files(directory="inputs"):
    """
    Creates a directory and populates it with compressed test files.
    """
    os.makedirs(directory, exist_ok=True)

    file_contents = {
        "file1.txt": "This is the first test file. It contains some words for counting.\nLine two.",
        "file2.txt": "Second file here. Some more words, different ones and repeated ones.",
        "empty.txt": "",
        "single_word.txt": "word"
    }

    for filename, content in file_contents.items():
        compressed_filepath = os.path.join(directory, filename + ".gz")
        with gzip.open(compressed_filepath, 'wt', encoding='utf-8') as f:
            f.write(content)
        print(f"Created {compressed_filepath}")

if __name__ == "__main__":
    create_compressed_test_files()
