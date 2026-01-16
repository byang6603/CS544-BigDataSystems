Make a test file called test.py in the app/ directory that can be run with the following command:

    docker run -e PROGRAM=<PROGRAM_NAME> p3-wordcount python3.13 -m pytest /app/test.py

    where PROGRAM_NAME is an environment variable called PROGRAM

Then run the program using subprocess from python with the following command:
    
    subprocess.run(["python3.13", PROGRAM_NAME, ...], ...)

Please include at least 6 tests to test the lite.py, flash.py, and pro.py files you previously generated. Additionally, each run of a parameterized test will count towards the 6, so testing a parameter with arrow, parquet, and csv will count for 3 of the 6 tests. Please make sure that final.py passes all 6 of the tests and ensure that each of the other implmentations will pass at least 1 of the tests. Lastly, at least one of the implementations should fail at least one of the tests.
