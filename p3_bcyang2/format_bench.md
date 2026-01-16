Create a file called format_bench.py in the /app directory that does the following:

	Runs with the commands:

		python3.13 format_bench.py <output_directory>

		docker run -v ./outputs:/outputs p3-wordcount python3.13 format_bench.py /outputs

	After the program finished running, the /outputs directory should contain the files formats.svg and formats.csv with columns: format (format of the tested file: csv, parquet, arrow) and read_seconds (time to read the count column and compute its sum)

	This program should generate exactly 256 txt.gz files, using a vocabulary of 1000 randomly generated words and each file should have 1000000 of those words

	Then run final.py 3 times on the inputs, each time in a different format (.csv .parquet .arrow). Then time how long it takes to read the data in each format and calculate the sum over the count column.
