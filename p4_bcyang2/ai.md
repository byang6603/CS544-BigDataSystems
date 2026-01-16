# AI-Assisted Project Report (20 points)


### **Question 1: Exploring the SQL Database and HDFS file size (5 points)**

A. How In Part 1, you were asked to use an AI assistant to find the necessary SQL commands to explore the `CS544` database. Using your own words (that is don't copy/paste AI output), summarize the AI's response. List the commands the AI suggested and what you discovered using them, such as the table names and the relevant columns for the join operation.(2 points)

Once you get the database container running, you can exec into it in interactive mode and run the commmand "mysql -u root -pabc CS544" to connect to the database as a root user using the password abc to the database named CS544. Once you input this command you can use commands such as "SHOW TABLES" to see available tables and. DESCRIBE <table_name> to see the columns of a specific table. After running DESCRIBE on the loans and loan_types table I saw that I could inner join them on loan_type_id

B. List the HDFS command that AI suggested for exploring the file size. (1 point)

docker exec p4-server-1 hdfs dfs -du -h hdfs://nn:9000/hdma-wi-2021.parquet

C. Using your own words (that is don't copy/paste AI output), summarize the AI's response for your question on why the file size might be different on HDFS. List any additional prompts (do not copy/paste the output for the prompts) that you had to use to get the AI assistant to talk about compression related details.

Some reasons that the file size could be the compression algorithm used. For example, formats like gzip are smaller but take more processing time to compress while the default algorithm snappy takes more space but also takes less time to compress. Additionally, different algorithms have their own overhead for computing schema, metadata, and handling null values. 

Some prompts that I asked the AI regarding compression are what are the different compression algorithms I can use to try to achieve the targeted file size, which algorithm I should use, and why some algorithms result in smaller file sizes than others.

### **Question 2: Understanding Performance (5 points)**

In Part 3B, you were instructed to ask an AI to explain why partitioned data queries are faster. Summarize the key points from the AI's response. 

Partitioned data queries are faster than non-partitioned data queries because data is partitioned by a particular column, for example county_code. Then we want to find the average loan amount for a particular county we just query the partition data instead of filtering out the data from an entire database. This is particularly useful for data that needs to be queries very often since we can just pay a small overhead at the start (source="create") but then subsequent queries to that same data become much faster (source="reuse"). In the case of this project, instead of reading all 426,716 rows we only need to filter out a specific county code which would be much smaller (only a few thousands or tens of thousands of rows). 

### **Question 3: Analyzing NameNode Logs (10 points)**

In Part 4, after killing a DataNode, you were required to collect the NameNode logs and use an AI to analyze them. Based on your interaction with the AI, answer the following:

A. How does the NameNode detect a DataNode failure? (2 points)

The NameNode detects a DataNode failure by having DataNodes send out heartbeat messages (usually every 3 seconds) to tell the NameNode that it is still up and running. The NameNode then tracks a list of all active DataNodes and the last time a heartbeat message was received from each DataNode. If the NameNode does not receive a heartbeat from a DataNode after a prolonged period of time (say 10 minutes), it marks the DataNode as dead. 

B. What specific log messages indicate that blocks are now under-replicated?(2 points)

The message "2025-10-28 22:16:01,240 INFO hdfs.StateChange: BLOCK* removeDeadDatanode: lost heartbeat from 172.18.0.7:9866, removeBlocksFromBlockMap true" indicates that the blocks stored on the dead DataNode are being removed from the block map, which causes under-replication.

This line here "2025-10-28 22:16:01,247 INFO net.NetworkTopology: Removing a node: /default-rack/172.18.0.7:9866" confirms that the NameNode removed the dead DataNode from the HDFS, indicating that the blocks on that DataNode are lost and under-replicated.

C. How long did HDFS take to officially mark the DataNode as dead?(3 points)

According to the namenode_logs.txt file, it took 3 minutes and 11 seconds for HDFS to make the DataNode as dead.

D. What recovery mechanisms did HDFS attempt automatically?(3 points)

Some mechanisms that HDFS used to automatically recover are marking the old DataNode as dead and removing it from the network topology as seen in this line "2025-10-28 22:16:01,240 INFO hdfs.StateChange: BLOCK* removeDeadDatanode: lost heartbeat from 172.18.0.7:9866, removeBlocksFromBlockMap true". Now that HDFS knows that this DataNode is dead, it knows which blocks have been lost. Then it tries to allocate new blocks on healthy DataNodes to restore the data as seen here "2025-10-28 22:17:23,703 INFO hdfs.StateChange: BLOCK* allocate blk_1073741843_1019, replicas=172.18.0.6:9866 for /partitions/55001.parquet._COPYING_".