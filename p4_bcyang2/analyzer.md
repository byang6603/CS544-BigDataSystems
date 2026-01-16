Create a performance analyzer that does the following:

1. Create a file called performance_analyzer.py that:
    - Deletes /partitions directory in a running container using subprocess and docker exec commands to ensure fair testing: docker exec p4-server-1 hdfs dfs -rm -r hdfs://nn:9000/partitions/
    - Loops through these county codes [55001, 55003, 55027, 55059, 55133], performing CalcAvgLoan defined in the gRPC calls found in server.py
    - For each of these county codes make 2 consecutive subprocess.run() to measure the time it takes to perform docker exec p4-server-1 python3 client.py CalcAvgLoan -c <county_code> twice
    - Uses time.monotonic() to measure the time it takes to perform the first (create) and second (reuse) call
    - Save the results and once done with all of the county codes calculate the average create and reuse time
    - Generates a bar chart that compares the averages of the create and reuse times, save this chart as performance_analysis.png
    - Generates a performance_results.csv file that has columns: operation and time. The operation column should contain which operation(create/reuse) was measured and the time columns contains the average time it took to complete the operation. For example:
        - operation, time
          create, 0.850
          reuse, 0.650

2. Create a Dockerfile.analyzer file that:
    - Is run with this command: 
        docker run --rm \
            --network=p4_default \
            -v /var/run/docker.sock:/var/run/docker.sock \
            -v "$(pwd)/outputs:/app/outputs" \
            p4-analyzer
    - Saves the plot to an outputs directory inside the container

Libaries:
    - subprocess for docker exec commands
    - time to measure time to perform tasks
    - matplotlib to generate plots
    - pandas for manipulating and generating csv file
